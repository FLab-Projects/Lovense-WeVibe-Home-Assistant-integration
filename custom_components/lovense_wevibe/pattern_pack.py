"""The built-in pattern pack: long, multi-channel sessions from tiny recipes.

pattern_pack.json holds 100 recipes (category, seed, length); ``compose``
turns one into a Pattern, deterministically, when it is first needed. Every
pattern drives every kind of output a supported toy has, each with its own
voice, so any toy gets its full range:

- ``vibrate``    the lead: the category's motif under the session arc
- ``vibrate:1``  a second motor answering the first (phase-shifted motif)
- ``vibrate:2``  a third motor (Lovense Lapis): a slower, deeper voice
- ``rotate``     speed follows the arc, direction turns at phrase ends
- ``constrict``  the air pump: steady holds of several seconds (it is slow)
- ``oscillate``  thrusting speed: the arc with a slow sway

A session has an arc — warm-up, build, peaks, cool-down — that ends where it
began, so the loop is seamless. Lengths are 8 to 20 minutes: about as long
as a typical session; the pattern loops beyond that.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Callable
import math
import random
import time
from typing import Any

from .pattern_model import Keyframe, Pattern, simplify

CATEGORIES = (
    "wave",
    "pulse",
    "heartbeat",
    "tease",
    "edge",
    "climb",
    "ocean",
    "storm",
    "spiral",
    "drift",
)
TRACKS = ("vibrate", "vibrate:1", "vibrate:2", "rotate", "constrict", "oscillate")
#: samples per track before simplifying (rhythmic categories need fine steps)
_SAMPLE_BUDGET = 6_000
#: how much of a session is composed first, so playback starts at once
HEAD_MS = 90_000
_MIN_STEP_MS = {"pulse": 150, "heartbeat": 150}
_TOLERANCE = 0.02


def _smoothstep(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def _lerp(a: float, b: float, x: float) -> float:
    return a + (b - a) * _smoothstep(x)


class _Noise:
    """Smooth 1-D value noise: random points every ``spacing`` ms, eased between."""

    def __init__(self, rng: random.Random, spacing: float, low: float = 0.0, high: float = 1.0):
        # its own generator: points are drawn lazily, and how far one curve is
        # sampled must not change the others (a session's head equals its start)
        self._rng = random.Random(rng.random())
        self._spacing = spacing
        self._low, self._high = low, high
        self._points: dict[int, float] = {}

    def _point(self, index: int) -> float:
        if index not in self._points:
            self._points[index] = self._rng.uniform(self._low, self._high)
        return self._points[index]

    def __call__(self, t: float) -> float:
        position = t / self._spacing
        index = int(position)
        return _lerp(self._point(index), self._point(index + 1), position - index)


# -- the session arc --------------------------------------------------------------


def _arc(category: str, rng: random.Random, duration: float) -> Callable[[float], float]:
    """Overall intensity 0..1 over the pattern; starts and ends at the same level."""
    start = 0.28
    if category == "drift":
        wander = _Noise(rng, 45_000, 0.25, 0.55)
        return lambda t: _lerp(start, wander(t), min(t, duration - t) / 30_000)
    if category == "edge":
        cycles = rng.randint(4, 6)
        span = duration / cycles

        def edge(t: float) -> float:
            local = (t % span) / span
            if local < 0.82:  # a long climb to the brink...
                return 0.3 + 0.65 * _smoothstep(local / 0.82) ** 1.6
            if local < 0.87:  # ...a sudden stop...
                return _lerp(0.95, 0.12, (local - 0.82) / 0.05)
            return _lerp(0.12, 0.3, (local - 0.87) / 0.13)  # ...and a soft return

        return edge
    if category == "climb":
        steps = rng.randint(6, 9)

        def climb(t: float) -> float:
            x = t / duration
            if x > 0.9:
                return _lerp(0.95, start, (x - 0.9) / 0.1)
            level = math.floor(x / 0.9 * steps) / (steps - 1)
            return start + (0.95 - start) * min(1.0, level)

        return climb
    peaks = _Noise(rng, 20_000, 0.0, 1.0)
    calm = 0.15 if category == "storm" else 0.0
    high = 1.0

    def arc(t: float) -> float:
        x = t / duration
        if x < 0.12:  # warm-up
            level = _lerp(start, 0.42, x / 0.12)
        elif x < 0.58:  # build
            level = _lerp(0.42, 0.8, (x - 0.12) / 0.46)
        elif x < 0.86:  # peaks
            level = 0.8 + (high - 0.8) * peaks(t)
        else:  # cool-down, back to the start for a seamless loop
            level = _lerp(0.85, start, (x - 0.86) / 0.14)
        return min(1.0, level + calm)

    return arc


# -- motifs: 0..1 shapes on top of the arc ---------------------------------------


class _Motif:
    """A category's rhythm for one voice; ``speed`` scales its tempo."""

    def __init__(
        self, category: str, rng: random.Random, arc: Callable[[float], float], speed: float
    ):
        self.category = category
        self.rng = rng
        self.arc = arc
        self.speed = speed
        self.phase = rng.random() * math.tau
        self.last_t = 0.0
        self.noise = _Noise(rng, rng.uniform(2_500, 6_000))
        self.period = _Noise(rng, 40_000, 0.7, 1.3)
        self.bursts = self._bursts() if category in ("tease", "storm") else []
        self.burst_starts = [burst[0] for burst in self.bursts]

    def _bursts(self) -> list[tuple[float, float, float]]:
        storm = self.category == "storm"
        out: list[tuple[float, float, float]] = []
        t = 0.0
        while t < 25 * 60_000 / self.speed:
            t += self.rng.uniform(800, 2_500) if storm else self.rng.uniform(2_000, 9_000)
            length = self.rng.uniform(300, 1_500) if storm else self.rng.uniform(600, 3_000)
            out.append((t, t + length, self.rng.uniform(0.6, 1.0)))
            t += length
        return out

    def _advance(self, t: float, hertz: float) -> float:
        self.phase += math.tau * hertz * (t - self.last_t) / 1000
        self.last_t = t
        return self.phase

    def __call__(self, t: float) -> float:
        energy = self.arc(t)
        c = self.category
        if c in ("wave", "climb", "edge"):
            hertz = self.speed / (10 if c == "wave" else 7) / self.period(t)
            return 0.5 + 0.5 * math.sin(self._advance(t, hertz))
        if c == "pulse":  # on/off pulses, faster as the energy rises
            phase = self._advance(t, self.speed * (0.35 + 0.8 * energy))
            return _smoothstep((math.sin(phase) + 0.25) * 3)
        if c == "heartbeat":  # lub-dub, 45 to 90 beats a minute
            phase = self._advance(t, self.speed * (45 + 45 * energy) / 60) % math.tau
            beat = phase / math.tau

            def bump(start: float, width: float) -> float:
                x = (beat - start) / width
                return 0.5 - 0.5 * math.cos(math.tau * x) if 0 <= x <= 1 else 0.0

            return max(bump(0.0, 0.26), 0.7 * bump(0.3, 0.22))
        if c == "ocean":  # overlapping swells of 11, 17 and 29 seconds
            x = math.tau * t * self.speed / 1000
            return (3 + math.sin(x / 11 + self.phase) + math.sin(x / 17 + 2) + math.sin(x / 29)) / 6
        if c == "spiral":  # a chirp: each minute speeds up, then starts over
            cycle = (t * self.speed) % 60_000 / 60_000
            phase = self._advance(t, 0.15 + 1.1 * cycle)
            return 0.5 + 0.5 * math.sin(phase)
        if c in ("tease", "storm"):
            index = bisect_right(self.burst_starts, t * self.speed) - 1
            if index >= 0 and t * self.speed <= self.bursts[index][1]:
                return self.bursts[index][2]
            return 0.15 * self.noise(t) if c == "storm" else 0.0
        return self.noise(t)  # drift


# -- composing ------------------------------------------------------------------------


def _sampled(
    function: Callable[[float], float],
    duration: int,
    step: int,
    low: float = 0.0,
    head_ms: int | None = None,
) -> list[Keyframe]:
    frames = []
    end = min(duration, head_ms) if head_ms else duration
    for index, t in enumerate(range(0, end, step)):
        frames.append(Keyframe(t, round(min(1.0, max(low, function(t))), 3)))
        if index % 250 == 0:
            # composing runs in a worker thread: hand the GIL back to Home
            # Assistant's event loop now and then, so the UI never stalls
            time.sleep(0)
    # seamless loop; a head only holds its last value until the full pattern arrives
    frames.append(Keyframe(duration, frames[-1].value if end < duration else frames[0].value))
    return simplify(frames, _TOLERANCE)


def compose(recipe: dict[str, Any], name: str, head_ms: int | None = None) -> Pattern:
    """Build the pattern a recipe describes (same recipe, same pattern).

    ``head_ms`` samples only the beginning (the rest holds): a few
    milliseconds of work, so a session starts at once while the whole of it
    is composed in the background. Up to ``head_ms`` it is the same pattern.
    """
    category = recipe["category"]
    rng = random.Random(f"{category}-{recipe['seed']}")
    duration = int(recipe["minutes"] * 60_000)
    step = max(_MIN_STEP_MS.get(category, 250), math.ceil(duration / _SAMPLE_BUDGET / 50) * 50)
    arc = _arc(category, rng, duration)
    floor = 0.08 if category in ("pulse", "heartbeat", "tease", "storm") else 0.35

    def voice(speed: float, offset: float = 0.0, depth: float = 1.0) -> Callable[[float], float]:
        motif = _Motif(category, random.Random(rng.random()), arc, speed)
        motif.phase += offset
        return lambda t: arc(t) * (floor + (1 - floor) * depth * motif(t) + (1 - depth) * 0.5)

    tracks = {
        "vibrate": _sampled(voice(1.0), duration, step, head_ms=head_ms),
        # the second motor answers the first: half a cycle later
        "vibrate:1": _sampled(voice(1.0, offset=math.pi), duration, step, head_ms=head_ms),
        # the third: half the tempo, a deeper voice
        "vibrate:2": _sampled(voice(0.5, depth=0.8), duration, step, head_ms=head_ms),
    }

    # rotation: speed follows the arc and a slow sway, direction turns at phrase ends
    sway = _Noise(rng, 9_000, 0.45, 1.0)
    turns: list[float] = []
    t = 0.0
    while t < duration:
        t += rng.uniform(25_000, 70_000)
        turns.append(t)

    def rotate(time: float) -> float:
        passed = bisect_right(turns, time)  # turns are in order: no scan per sample
        direction = -1 if passed % 2 else 1
        # slow down around each turn so the head does not jerk
        nearest = min(
            time - turns[passed - 1] if passed else 1e9,
            turns[passed] - time if passed < len(turns) else 1e9,
        )
        ease = _smoothstep(nearest / 1_500)
        return direction * arc(time) * sway(time) * ease

    tracks["rotate"] = _sampled(rotate, duration, step, low=-1.0, head_ms=head_ms)

    # air: the pump is slow, so steady holds of 6-15 s that follow the arc
    holds: list[Keyframe] = []
    t = 0
    while t < duration:
        level = round(min(1.0, arc(t) * rng.uniform(0.75, 1.15)), 2)
        holds.append(Keyframe(t, level, "step"))
        t += int(rng.uniform(6_000, 15_000))
    holds.append(Keyframe(duration, holds[0].value, "step"))
    tracks["constrict"] = holds

    # thrusting speed: the arc with a slow sway of its own
    thrust = _Noise(rng, 7_000, 0.55, 1.0)
    tracks["oscillate"] = _sampled(
        lambda time: arc(time) * thrust(time), duration, step, head_ms=head_ms
    )

    return Pattern(name=name, tracks=tracks, loop=True, tags=[category])


def recipes(count_per_category: int = 10) -> list[dict[str, Any]]:
    """The pack's recipes: 10 categories x 10 variants, 8-20 minutes each."""
    lengths = {
        "wave": (10, 14),
        "pulse": (8, 12),
        "heartbeat": (8, 12),
        "tease": (12, 16),
        "edge": (15, 20),
        "climb": (12, 16),
        "ocean": (15, 20),
        "storm": (8, 10),
        "spiral": (10, 14),
        "drift": (15, 20),
    }
    out = []
    for index in range(len(CATEGORIES) * count_per_category):
        category = CATEGORIES[index // count_per_category]
        low, high = lengths[category]
        variant = index % count_per_category
        out.append(
            {
                "category": category,
                "number": index + 1,
                "seed": 1000 + index,
                "minutes": low + (high - low) * variant / (count_per_category - 1),
            }
        )
    return out
