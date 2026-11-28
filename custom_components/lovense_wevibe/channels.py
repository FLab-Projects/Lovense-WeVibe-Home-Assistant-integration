"""Fit a pattern to a toy: which track drives which output (pure logic).

Patterns are written for some set of outputs and played on toys with
others: a Nora has vibration and rotation, a Max vibration and air
constriction, a Lush a single vibrator. ``plan_channels`` decides, once per
pattern and toy, where every output takes its value from:

1. **direct** — the output's own track (``vibrate:1``, then ``vibrate``,
   which drives every vibrator).
2. **adapted** — a track the toy has no output for goes to a free output of
   another kind, so nothing in the pattern is lost: a Nora pattern's rotation
   becomes the Max's constriction, a Max pattern's constriction the Nora's
   rotation, a second vibrator's track a rotation.
3. **derived** — outputs still without a source follow the pattern's main
   track, so a plain vibration pattern moves every output of the toy.

Values are converted on the way: signed rotation feeds unsigned outputs as
its magnitude, and the air pump (``constrict``) — slow by nature — gets a
two-second average of any other kind of track instead of every flicker.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Literal

from .pattern_model import SIGNED_TRACKS, track_kind

Mode = Literal["direct", "adapted", "derived"]

#: which kinds of a spare track fit an output best, in order
PREFERENCE: dict[str, tuple[str, ...]] = {
    "vibrate": ("vibrate", "oscillate", "constrict", "rotate"),
    "oscillate": ("oscillate", "vibrate", "constrict", "rotate"),
    "rotate": ("rotate", "oscillate", "constrict", "vibrate"),
    "constrict": ("constrict", "oscillate", "rotate", "vibrate"),
}
#: the main track, when a pattern has several
MAIN_ORDER = ("vibrate", "oscillate", "constrict", "rotate")

SLOW_WINDOW_MS = 2000
SLOW_SAMPLES = 8


@dataclass(frozen=True, slots=True)
class Channel:
    """Source of one output."""

    kind: str
    index: int
    track: str
    mode: Mode

    @property
    def magnitude(self) -> bool:
        """Signed source into an unsigned output: use |value|."""
        return track_kind(self.track) in SIGNED_TRACKS and self.kind not in SIGNED_TRACKS

    @property
    def slow(self) -> bool:
        """Air pump fed by a faster kind of track: average it."""
        return self.kind == "constrict" and track_kind(self.track) != "constrict"


@dataclass(frozen=True, slots=True)
class ChannelPlan:
    channels: tuple[Channel, ...]
    unused: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        return {
            "channels": [
                {
                    "output": f"{channel.kind}:{channel.index}",
                    "kind": channel.kind,
                    "index": channel.index,
                    "track": channel.track,
                    "mode": channel.mode,
                }
                for channel in self.channels
            ],
            "unused": list(self.unused),
        }


def main_track(tracks: Sequence[str]) -> str:
    for kind in MAIN_ORDER:
        for track in tracks:
            if track_kind(track) == kind:
                return track
    return tracks[0]


def _sort_key(track: str) -> tuple[int, int]:
    kind = track_kind(track)
    index = int(track.split(":", 1)[1]) if ":" in track else -1
    return (MAIN_ORDER.index(kind) if kind in MAIN_ORDER else len(MAIN_ORDER), index)


def plan_channels(
    tracks: Iterable[str], outputs: Sequence[tuple[str, int]], *, adapt: bool = True
) -> ChannelPlan:
    """Map pattern tracks onto (kind, index) outputs.

    With ``adapt`` off only direct matches play; other outputs stay still.
    """
    names = sorted(set(tracks), key=_sort_key)
    if not names or not outputs:
        return ChannelPlan((), tuple(names))
    plan: dict[tuple[str, int], Channel] = {}
    used: set[str] = set()

    for kind, index in outputs:
        for track in (f"{kind}:{index}", kind):
            if track in names:
                plan[(kind, index)] = Channel(kind, index, track, "direct")
                used.add(track)
                break

    if not adapt:
        return ChannelPlan(
            tuple(plan[output] for output in outputs if output in plan),
            tuple(track for track in names if track not in used),
        )

    for kind, index in outputs:
        if (kind, index) in plan:
            continue
        spare = [track for track in names if track not in used]
        for wanted in PREFERENCE.get(kind, MAIN_ORDER):
            match = next((track for track in spare if track_kind(track) == wanted), None)
            if match is not None:
                plan[(kind, index)] = Channel(kind, index, match, "adapted")
                used.add(match)
                break

    main = main_track(names)
    for kind, index in outputs:
        if (kind, index) not in plan:
            plan[(kind, index)] = Channel(kind, index, main, "derived")
            used.add(main)

    return ChannelPlan(
        tuple(plan[output] for output in outputs),
        tuple(track for track in names if track not in used),
    )


def channel_value(
    channel: Channel, value_at: Callable[[str, float], float | None], time_ms: float
) -> float:
    """Value of one output at ``time_ms`` (0..1, rotation -1..1)."""
    if channel.slow:
        step = SLOW_WINDOW_MS / SLOW_SAMPLES
        samples = [
            value_at(channel.track, max(0.0, time_ms - step * n)) or 0.0
            for n in range(SLOW_SAMPLES)
        ]
        value = sum(abs(sample) for sample in samples) / SLOW_SAMPLES
    else:
        value = value_at(channel.track, time_ms) or 0.0
    if channel.magnitude:
        value = abs(value)
    return value
