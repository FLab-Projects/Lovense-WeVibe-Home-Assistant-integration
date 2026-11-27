"""Pattern converters: import from community formats, export, share codes.

Pure logic (no Home Assistant imports). Every importer returns a v2
``Pattern``; see pattern_model.py for the format.

Supported inputs (auto-detected by ``parse``):
- v2 JSON and share codes ("LWP1:...")
- Lovense Pattern: ``V:1;F:v,r;S:100#`` rule + ``20;10;5`` strengths
  (one string, two lines, or a JSON object with ``rule``/``strength``)
- Lovense PatternV2: JSON with ``actions: [{ts, pos}]``
- Funscript: JSON with ``actions: [{at, pos}]``; intensity from stroke speed
  (vibrators) or from position (strokers, pumps); axis files such as
  ``*.twist.funscript`` map to rotation
- CSV: ``time_ms,value`` rows or one value per row
- a plain sequence of levels 0-20: ``5,10,0``
"""

from __future__ import annotations

import base64
import binascii
import csv
import io
import itertools
import json
import math
import random
import re
from typing import Any, Literal
import zlib

from .pattern_model import (
    Keyframe,
    Pattern,
    PatternError,
    from_levels,
    simplify,
)

SHARE_PREFIX = "LWP1:"
MAX_INPUT_BYTES = 2 * 1024 * 1024

FunscriptMode = Literal["speed", "position"]

#: funscript stroke speed (position units per second) treated as full power
FULL_SPEED = 400.0
#: resampling grid for speed-derived intensity
SPEED_GRID_MS = 100

#: Lovense function codes -> our track names
_LOVENSE_FUNCTIONS = {
    "v": "vibrate",
    "r": "rotate",
    "p": "constrict",
    "o": "oscillate",
    "t": "oscillate",
}
_LOVENSE_RULE_RE = re.compile(
    r"V:(?P<version>\d+);F:(?P<functions>[a-z,]*);S:(?P<interval>\d+)#", re.IGNORECASE
)
_SEQUENCE_RE = re.compile(r"^\s*\d{1,3}(?:\s*[,;\s]\s*\d{1,3})*\s*$")
#: funscript axis suffixes -> track
_AXIS_TRACKS = {"twist": "rotate", "vib": "vibrate", "pump": "constrict"}


class PatternImportError(PatternError):
    """The payload is not a pattern this module understands."""


# -- entry point --------------------------------------------------------------


def parse(
    payload: str,
    *,
    filename: str | None = None,
    name: str | None = None,
    funscript_mode: FunscriptMode | None = None,
    step_ms: int = 500,
) -> Pattern:
    """Detect the format of ``payload`` and convert it to a Pattern."""
    if len(payload.encode("utf-8", errors="ignore")) > MAX_INPUT_BYTES:
        raise PatternImportError("pattern file is larger than 2 MB")
    text = payload.strip().lstrip("﻿")
    if not text:
        raise PatternImportError("empty pattern")
    base_name = name or _name_from_filename(filename)

    if text.startswith(SHARE_PREFIX):
        pattern = decode_share_code(text)
    elif text.startswith(("{", "[")):
        pattern = _parse_json(text, filename, base_name, funscript_mode)
    elif _LOVENSE_RULE_RE.search(text):
        pattern = from_lovense(text, name=base_name)
    elif _SEQUENCE_RE.match(text) and "\n" not in text:
        levels = [int(part) for part in re.split(r"[,;\s]+", text.strip()) if part]
        pattern = from_sequence(levels, step_ms, name=base_name)
    else:
        pattern = from_csv(text, step_ms=step_ms, name=base_name)
    if name:
        pattern.name = name
    return pattern


def _name_from_filename(filename: str | None) -> str:
    if not filename:
        return "Imported pattern"
    stem = filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    for suffix in (".funscript", ".json", ".csv", ".txt"):
        if stem.lower().endswith(suffix):
            stem = stem[: -len(suffix)]
    stem = re.sub(r"\.(twist|vib|pump|surge|sway|roll|pitch)$", "", stem, flags=re.I)
    return stem.replace("_", " ").strip() or "Imported pattern"


def _parse_json(
    text: str, filename: str | None, name: str, funscript_mode: FunscriptMode | None
) -> Pattern:
    try:
        data: Any = json.loads(text)
    except json.JSONDecodeError as err:
        raise PatternImportError(f"invalid JSON: {err.msg}") from err
    if isinstance(data, dict) and "tracks" in data:
        return Pattern.from_dict(data)
    if isinstance(data, dict) and "rule" in data and "strength" in data:
        return from_lovense(f"{data['rule']}{data['strength']}", name=name)
    actions = data.get("actions") if isinstance(data, dict) else data
    if not isinstance(actions, list) or not actions:
        raise PatternImportError("JSON has neither tracks nor actions")
    first = actions[0]
    if isinstance(first, dict) and "ts" in first:
        return from_lovense_v2(actions, name=name)
    if isinstance(first, dict) and "at" in first:
        track = _axis_track(filename)
        inverted = bool(data.get("inverted")) if isinstance(data, dict) else False
        mode = funscript_mode or ("position" if track != "vibrate" else "speed")
        return from_funscript(actions, mode=mode, track=track, inverted=inverted, name=name)
    raise PatternImportError("unknown JSON actions format")


def _axis_track(filename: str | None) -> str:
    if filename:
        match = re.search(r"\.([a-z]+)\.funscript$", filename.lower())
        if match and match.group(1) in _AXIS_TRACKS:
            return _AXIS_TRACKS[match.group(1)]
    return "vibrate"


# -- importers ----------------------------------------------------------------


def from_sequence(levels: list[int], step_ms: int = 500, *, name: str = "Sequence") -> Pattern:
    """Levels 0-20 at a fixed step (the classic sequence entity)."""
    if any(level < 0 or level > 20 for level in levels):
        raise PatternImportError("sequence levels must be 0-20")
    return from_levels(levels, max(50, int(step_ms)), name=name)


def from_lovense(text: str, *, name: str = "Lovense pattern") -> Pattern:
    """Lovense Pattern rule + strengths, e.g. ``V:1;F:v,r;S:100#20;10;5``."""
    match = _LOVENSE_RULE_RE.search(text)
    if match is None:
        raise PatternImportError("no Lovense rule (V:1;F:...;S:...#) found")
    interval = max(100, int(match.group("interval")))
    functions = [f for f in match.group("functions").lower().split(",") if f]
    tracks = sorted({_LOVENSE_FUNCTIONS[f] for f in functions if f in _LOVENSE_FUNCTIONS})
    if not tracks:
        tracks = ["vibrate"]  # an empty F: means every function
    strengths = re.findall(r"\d+", text[match.end() :])
    if not strengths:
        raise PatternImportError("Lovense pattern has no strength values")
    values = [min(20, int(value)) / 20 for value in strengths]
    frames = [Keyframe(index * interval, value, "step") for index, value in enumerate(values)]
    frames.append(Keyframe(len(values) * interval, values[-1], "step"))
    return Pattern(name=name, tracks=dict.fromkeys(tracks, frames))


def from_lovense_v2(actions: list[Any], *, name: str = "Lovense pattern") -> Pattern:
    """Lovense PatternV2 keyframes ``[{ts, pos}]`` (pos 0-100)."""
    try:
        frames = [Keyframe(int(action["ts"]), float(action["pos"]) / 100) for action in actions]
    except (KeyError, TypeError, ValueError) as err:
        raise PatternImportError(f"bad PatternV2 action: {err}") from err
    return Pattern(name=name, tracks={"vibrate": simplify(frames)})


def from_funscript(
    actions: list[Any],
    *,
    mode: FunscriptMode = "speed",
    track: str = "vibrate",
    inverted: bool = False,
    name: str = "Funscript",
) -> Pattern:
    """Funscript ``[{at, pos}]`` to an intensity track."""
    try:
        points = sorted(
            (int(action["at"]), min(100.0, max(0.0, float(action["pos"])))) for action in actions
        )
    except (KeyError, TypeError, ValueError) as err:
        raise PatternImportError(f"bad funscript action: {err}") from err
    if inverted:
        points = [(at, 100.0 - pos) for at, pos in points]
    if len(points) < 2:
        raise PatternImportError("funscript needs at least two actions")
    start = points[0][0]
    points = [(at - start, pos) for at, pos in points]

    if track == "rotate":
        frames = [Keyframe(at, (pos - 50.0) / 50.0) for at, pos in points]
    elif mode == "position":
        frames = [Keyframe(at, pos / 100.0) for at, pos in points]
    else:
        frames = _speed_frames(points)
    return Pattern(name=name, tracks={track: simplify(frames, 0.02)}, loop=False)


def _speed_frames(points: list[tuple[int, float]]) -> list[Keyframe]:
    """Stroke speed per segment -> intensity, resampled and lightly smoothed."""
    segments: list[tuple[int, int, float]] = []
    for (t0, p0), (t1, p1) in itertools.pairwise(points):
        if t1 <= t0:
            continue
        speed = abs(p1 - p0) / (t1 - t0) * 1000.0  # units per second
        segments.append((t0, t1, min(1.0, speed / FULL_SPEED)))
    if not segments:
        raise PatternImportError("funscript has no movement")
    end = segments[-1][1]
    values: list[float] = []
    index = 0
    for time in range(0, end + SPEED_GRID_MS, SPEED_GRID_MS):
        while index < len(segments) - 1 and segments[index][1] <= time:
            index += 1
        t0, t1, value = segments[index]
        values.append(value if t0 <= time <= t1 else 0.0)
    # 3-tap moving average keeps peaks but removes single-sample spikes
    smooth = [
        sum(values[max(0, i - 1) : i + 2]) / len(values[max(0, i - 1) : i + 2])
        for i in range(len(values))
    ]
    return [Keyframe(i * SPEED_GRID_MS, value) for i, value in enumerate(smooth)]


def from_csv(text: str, *, step_ms: int = 500, name: str = "CSV pattern") -> Pattern:
    """``time_ms,value`` rows, or one value per row at ``step_ms``."""
    rows: list[list[float]] = []
    for row in csv.reader(io.StringIO(text)):
        cells = [cell.strip() for cell in row if cell.strip()]
        if not cells:
            continue
        try:
            rows.append([float(cell) for cell in cells[:2]])
        except ValueError:
            if rows:
                raise PatternImportError(f"bad CSV row: {row!r}") from None
            continue  # header line
    if not rows:
        raise PatternImportError("no CSV values found")
    if all(len(row) == 2 for row in rows):
        times = [row[0] for row in rows]
        values = [row[1] for row in rows]
        if any(b < a for a, b in itertools.pairwise(times)):
            raise PatternImportError("CSV times must increase")
    else:
        values = [row[-1] for row in rows]
        times = [index * step_ms for index in range(len(values))]
    peak = max(values)
    scale = 1.0 if peak <= 1.0 else 20.0 if peak <= 20.0 else 100.0
    frames = [Keyframe(int(t), v / scale) for t, v in zip(times, values, strict=True)]
    return Pattern(name=name, tracks={"vibrate": simplify(frames)})


# -- share codes and export ---------------------------------------------------


def encode_share_code(pattern: Pattern) -> str:
    raw = json.dumps(pattern.to_dict(), separators=(",", ":")).encode()
    return SHARE_PREFIX + base64.urlsafe_b64encode(zlib.compress(raw, 9)).decode().rstrip("=")


def decode_share_code(code: str) -> Pattern:
    body = code.strip().removeprefix(SHARE_PREFIX)
    try:
        raw = zlib.decompress(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        return Pattern.from_dict(json.loads(raw))
    except (binascii.Error, ValueError, zlib.error) as err:
        raise PatternImportError("invalid share code") from err


def to_funscript(pattern: Pattern, track: str = "vibrate", step_ms: int = 100) -> dict[str, Any]:
    """Export one track as a funscript (intensity as position 0-100)."""
    frames = pattern.tracks.get(track) or next(iter(pattern.tracks.values()))
    end = frames[-1].time_ms
    actions = []
    for time in range(0, end + 1, step_ms):
        value = pattern.value_at(track, time)
        value = frames[0].value if value is None else value
        actions.append({"at": time, "pos": round(abs(value) * 100)})
    return {"version": "1.0", "inverted": False, "range": 100, "actions": actions}


def to_lovense(pattern: Pattern, max_values: int = 50) -> dict[str, str]:
    """Export as a Lovense Pattern rule/strength pair (vibrate track)."""
    track = "vibrate" if "vibrate" in pattern.tracks else next(iter(pattern.tracks))
    duration = pattern.duration_ms
    interval = max(100, math.ceil(duration / max_values / 100) * 100)
    count = max(1, min(max_values, math.ceil(duration / interval)))
    values = [
        round(abs(pattern.value_at(track, index * interval) or 0.0) * 20) for index in range(count)
    ]
    functions = sorted(
        {
            code
            for code, name in _LOVENSE_FUNCTIONS.items()
            if name in pattern.tracks and code != "t"
        }
    ) or ["v"]
    return {
        "rule": f"V:1;F:{','.join(functions)};S:{interval}#",
        "strength": ";".join(str(value) for value in values),
    }


# -- generators (built-in modes) ------------------------------------------------


def generate(kind: str, seed: int | None = None) -> Pattern:
    """Built-in generated patterns."""
    if kind == "wave":
        frames = [Keyframe(i * 500, (math.sin(i * math.pi / 6) + 1) / 2) for i in range(13)]
        return Pattern(name="wave", tracks={"vibrate": frames, "rotate": _rotation_wave()})
    if kind == "pulse":
        frames = [Keyframe(i * 1000, 1.0 if i % 2 == 0 else 0.0, "step") for i in range(3)]
        return Pattern(name="pulse", tracks={"vibrate": frames})
    if kind == "ramp":
        frames = [
            Keyframe(0, 0.0, "step"),
            Keyframe(4000, 1.0),
            Keyframe(4000 + 1, 0.0, "step"),
        ]
        return Pattern(name="ramp", tracks={"vibrate": frames})
    if kind == "random":
        rng = random.Random(seed)
        level, frames = 0.5, []
        for i in range(21):
            level = min(1.0, max(0.0, level + rng.uniform(-0.4, 0.4)))
            frames.append(Keyframe(i * 1000, level, "ease"))
        return Pattern(name="random", tracks={"vibrate": frames}, generator="random")
    raise PatternImportError(f"unknown generator {kind!r}")


def _rotation_wave() -> list[Keyframe]:
    return [Keyframe(i * 1000, math.sin(i * math.pi / 3)) for i in range(7)]


GENERATORS = ("wave", "pulse", "ramp", "random")
