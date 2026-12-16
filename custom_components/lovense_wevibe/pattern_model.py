"""Pattern format v2: device-independent keyframe tracks (pure logic).

A pattern is a set of tracks, one per output kind. Each track is a list of
keyframes ``(time_ms, value, interpolation)`` with values normalized to 0..1
(rotation: -1..1). Playback scales values to each toy's range and limit, so
one pattern plays on any toy.

Serialized form::

    {
      "format": "lovense_wevibe.pattern", "version": 2,
      "name": "Slow tease", "author": "...", "tags": ["soft"], "loop": true,
      "tracks": {"vibrate": [[0, 0.0], [800, 0.6, "ease"], [1500, 1.0]]}
    }

Track names are output types (``vibrate``, ``rotate``, ``constrict``,
``oscillate``); ``vibrate:1`` addresses only the second vibrator.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
import math
from typing import Any, Literal

FORMAT = "lovense_wevibe.pattern"
VERSION = 2

Interpolation = Literal["step", "linear", "ease"]
INTERPOLATIONS: tuple[Interpolation, ...] = ("step", "linear", "ease")

TRACK_TYPES = ("vibrate", "rotate", "constrict", "oscillate")
#: tracks whose values are signed (-1..1)
SIGNED_TRACKS = frozenset({"rotate"})

MAX_DURATION_MS = 2 * 60 * 60 * 1000  # two hours
MAX_KEYFRAMES = 20_000
MAX_NAME_LENGTH = 60
#: thumbnails (Pattern.preview): characters per track, 32 levels each
PREVIEW_POINTS = 48
PREVIEW_ALPHABET = "0123456789abcdefghijklmnopqrstuv"
_PREVIEW_SUBSAMPLES = 8


class PatternError(ValueError):
    """Invalid pattern data."""


@dataclass(frozen=True, slots=True)
class Keyframe:
    """Value reached at ``time_ms``; ``interp`` shapes the way towards it."""

    time_ms: int
    value: float
    interp: Interpolation = "linear"


def track_kind(track: str) -> str:
    """Output type of a track name ("vibrate:1" -> "vibrate")."""
    return track.split(":", 1)[0]


def valid_track_name(track: str) -> bool:
    """``vibrate``, ``vibrate:1``, ... (an output type, optionally with an index)."""
    kind, _, index = track.partition(":")
    return kind in TRACK_TYPES and (not index or index.isdigit())


@dataclass(slots=True)
class Pattern:
    """A named set of keyframe tracks."""

    name: str
    tracks: dict[str, list[Keyframe]]
    loop: bool = True
    author: str | None = None
    tags: list[str] = field(default_factory=list)
    #: built-in generator that renews the pattern every cycle ("random")
    generator: str | None = None
    _times: dict[str, list[int]] = field(default_factory=dict, repr=False, compare=False)

    def __post_init__(self) -> None:
        self.name = (self.name or "").strip()[:MAX_NAME_LENGTH] or "Pattern"
        clean: dict[str, list[Keyframe]] = {}
        total = 0
        for track, frames in self.tracks.items():
            if not valid_track_name(track):
                raise PatternError(f"unknown track {track!r}")
            low = -1.0 if track_kind(track) in SIGNED_TRACKS else 0.0
            ordered = sorted(frames, key=lambda frame: frame.time_ms)
            result: list[Keyframe] = []
            for frame in ordered:
                if not math.isfinite(frame.value) or frame.time_ms < 0:
                    raise PatternError(f"bad keyframe {frame} in {track}")
                if frame.time_ms > MAX_DURATION_MS:
                    raise PatternError("pattern is longer than two hours")
                value = min(1.0, max(low, float(frame.value)))
                if result and result[-1].time_ms == frame.time_ms:
                    result[-1] = Keyframe(frame.time_ms, value, frame.interp)
                else:
                    result.append(Keyframe(int(frame.time_ms), value, frame.interp))
            if result:
                clean[track] = result
                total += len(result)
        if not clean:
            raise PatternError("pattern has no keyframes")
        if total > MAX_KEYFRAMES:
            raise PatternError(f"pattern has more than {MAX_KEYFRAMES} keyframes")
        self.tracks = clean

    # -- timing ------------------------------------------------------------------

    @property
    def duration_ms(self) -> int:
        """Length of one cycle (last keyframe of any track, at least 100 ms)."""
        return max(100, max(frames[-1].time_ms for frames in self.tracks.values()))

    @property
    def keyframe_count(self) -> int:
        return sum(len(frames) for frames in self.tracks.values())

    def peak(self, track: str = "vibrate") -> float:
        frames = self.tracks.get(track) or next(iter(self.tracks.values()))
        return max(abs(frame.value) for frame in frames)

    def value_at(self, track: str, time_ms: float) -> float | None:
        """Track value at a time inside the cycle; None when the track is absent."""
        frames = self.tracks.get(track)
        if not frames:
            return None
        if (times := self._times.get(track)) is None:
            times = self._times[track] = [frame.time_ms for frame in frames]
        return sample(frames, time_ms, times)

    def preview(self, points: int = PREVIEW_POINTS) -> dict[str, str]:
        """A thumbnail of each track: one character per window (see PREVIEW_ALPHABET).

        Each character is the window's strongest value (signed tracks keep the
        sign), so fast rhythms show as an envelope rather than as noise.
        """
        duration = self.duration_ms
        out = {}
        for track in sorted(self.tracks):
            signed = track.split(":")[0] in SIGNED_TRACKS
            chars = []
            for window in range(points):
                start = duration * window / points
                values = [
                    self.value_at(track, start + duration * sub / (points * _PREVIEW_SUBSAMPLES))
                    or 0.0
                    for sub in range(_PREVIEW_SUBSAMPLES)
                ]
                value = max(values, key=abs)
                level = (value + 1) / 2 if signed else max(0.0, value)
                chars.append(PREVIEW_ALPHABET[round(min(1.0, max(0.0, level)) * 31)])
            out[track] = "".join(chars)
        return out

    # -- serialization -------------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "format": FORMAT,
            "version": VERSION,
            "name": self.name,
            "loop": self.loop,
            "tracks": {
                track: [
                    [frame.time_ms, round(frame.value, 4)]
                    if frame.interp == "linear"
                    else [frame.time_ms, round(frame.value, 4), frame.interp]
                    for frame in frames
                ]
                for track, frames in self.tracks.items()
            },
        }
        if self.author:
            data["author"] = self.author
        if self.tags:
            data["tags"] = list(self.tags)
        if self.generator:
            data["generator"] = self.generator
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Pattern:
        """Parse the serialized form; raises PatternError."""
        if not isinstance(data, Mapping):
            raise PatternError("pattern must be an object")
        if data.get("format", FORMAT) != FORMAT:
            raise PatternError(f"unknown format {data.get('format')!r}")
        tracks_data = data.get("tracks")
        if not isinstance(tracks_data, Mapping):
            raise PatternError("pattern has no tracks")
        tracks: dict[str, list[Keyframe]] = {}
        for track, frames in tracks_data.items():
            if not isinstance(frames, list):
                raise PatternError(f"track {track!r} must be a list")
            tracks[str(track)] = [_parse_keyframe(item) for item in frames]
        tags = data.get("tags") or []
        return cls(
            name=str(data.get("name") or "Pattern"),
            tracks=tracks,
            loop=bool(data.get("loop", True)),
            author=str(data["author"]) if data.get("author") else None,
            tags=[str(tag) for tag in tags if isinstance(tag, str)][:10],
            generator=str(data["generator"]) if data.get("generator") else None,
        )


def _parse_keyframe(item: Any) -> Keyframe:
    if not isinstance(item, (list, tuple)) or len(item) not in (2, 3):
        raise PatternError(f"bad keyframe {item!r}")
    try:
        time_ms = int(item[0])
        value = float(item[1])
    except (TypeError, ValueError) as err:
        raise PatternError(f"bad keyframe {item!r}") from err
    interp = item[2] if len(item) == 3 else "linear"
    if interp not in INTERPOLATIONS:
        raise PatternError(f"bad interpolation {interp!r}")
    return Keyframe(time_ms, value, interp)


def sample(frames: list[Keyframe], time_ms: float, times: list[int] | None = None) -> float:
    """Value of a keyframe list at a time (holds the ends)."""
    if time_ms <= frames[0].time_ms:
        return frames[0].value
    if times is None:
        times = [frame.time_ms for frame in frames]
    index = bisect_right(times, time_ms)
    if index >= len(frames):
        return frames[-1].value
    before, after = frames[index - 1], frames[index]
    if after.interp == "step":
        return before.value
    span = after.time_ms - before.time_ms
    fraction = (time_ms - before.time_ms) / span if span else 1.0
    if after.interp == "ease":
        fraction = (1 - math.cos(math.pi * fraction)) / 2
    return before.value + (after.value - before.value) * fraction


def simplify(frames: list[Keyframe], tolerance: float = 0.01) -> list[Keyframe]:
    """Drop keyframes a linear path reproduces within ``tolerance`` (RDP)."""
    if len(frames) < 3 or any(frame.interp != "linear" for frame in frames[1:]):
        return list(frames)
    keep = [False] * len(frames)
    keep[0] = keep[-1] = True
    stack = [(0, len(frames) - 1)]
    while stack:
        first, last = stack.pop()
        start, end = frames[first], frames[last]
        span = end.time_ms - start.time_ms
        worst, worst_index = 0.0, -1
        for index in range(first + 1, last):
            frame = frames[index]
            fraction = (frame.time_ms - start.time_ms) / span if span else 0.0
            expected = start.value + (end.value - start.value) * fraction
            error = abs(frame.value - expected)
            if error > worst:
                worst, worst_index = error, index
        if worst > tolerance and worst_index > 0:
            keep[worst_index] = True
            stack.append((first, worst_index))
            stack.append((worst_index, last))
    return [frame for frame, kept in zip(frames, keep, strict=True) if kept]


def from_levels(
    levels: Iterable[float],
    step_ms: int,
    *,
    scale: float = 20.0,
    name: str = "Sequence",
    interp: Interpolation = "step",
) -> Pattern:
    """A vibrate pattern from evenly spaced levels (0..scale)."""
    values = [float(level) / scale for level in levels]
    if not values:
        raise PatternError("empty sequence")
    frames = [Keyframe(index * step_ms, value, interp) for index, value in enumerate(values)]
    # hold the last value for one step so every level lasts step_ms
    frames.append(Keyframe(len(values) * step_ms, values[-1], "step"))
    return Pattern(name=name, tracks={"vibrate": frames})


def to_program(pattern: Pattern, step_ms: int, max_ms: int) -> str:
    """A pattern as a toy program: one strength digit (0-9) per ``step_ms``.

    A program has one channel: the strongest vibration at each moment (or of
    any track when the pattern has no vibration). Longer patterns are cut at
    ``max_ms``; the toy plays a program in a loop.
    """
    vibration = [track for track in pattern.tracks if track_kind(track) == "vibrate"]
    tracks = vibration or list(pattern.tracks)
    steps = max(1, min(pattern.duration_ms, max_ms) // step_ms)
    digits = []
    for step in range(steps):
        value = max(abs(pattern.value_at(track, step * step_ms) or 0.0) for track in tracks)
        level = round(min(1.0, value) * 20)
        # as Lovense Remote stores 0-20: anything above 0 stays audible
        digits.append("0" if level == 0 else str(max(1, level * 9 // 20)))
    return "".join(digits)
