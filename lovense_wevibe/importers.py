"""Import community patterns: funscript JSON, CSV and plain sequences.

The Lovense/XToys ecosystem shares patterns as Funscript (JSON actions with
millisecond timestamps and 0-100 positions) or simple CSV/sequence text. This
module converts them to our step sequence (levels 0-20).
"""

from __future__ import annotations

import json
import re
from typing import Any

_SEQUENCE_RE = re.compile(r"^\s*\d{1,2}(?:\s*,\s*\d{1,2})*\s*$")


class PatternImportError(ValueError):
    """Raised when the imported pattern cannot be parsed."""


def parse_pattern_text(text: str, step: float = 0.5) -> list[int]:
    """Parse a pattern payload (funscript JSON, CSV, or plain sequence).

    Returns levels 0-20. `step` is the resulting step duration in seconds.
    """
    stripped = text.strip()
    if not stripped:
        raise PatternImportError("empty pattern")

    # 1) Funscript JSON: {"actions": [{"at": ms, "pos": 0-100}, ...]}
    if stripped.startswith("{"):
        try:
            data: Any = json.loads(stripped)
        except json.JSONDecodeError as err:
            raise PatternImportError(f"invalid JSON: {err}") from err
        actions = data.get("actions") if isinstance(data, dict) else None
        if not isinstance(actions, list) or not actions:
            raise PatternImportError("no actions in funscript")
        return _funscript_to_sequence(actions, step)

    # 2) plain comma sequence (single line)
    if _SEQUENCE_RE.match(stripped):
        return parse_sequence_plain(stripped)

    # 3) CSV lines: "time,level" (time column ignored; levels resampled)
    lines = [line.strip() for line in stripped.splitlines() if line.strip()]
    csv_levels: list[int] = []
    for line in lines:
        parts = [part.strip() for part in line.split(",")]
        if len(parts) != 2:
            raise PatternImportError(f"bad CSV line: {line!r}")
        csv_levels.append(_parse_level(parts[1], allow_hundred=True))
    if not csv_levels:
        raise PatternImportError("no levels found")
    return csv_levels


def _parse_level(token: str, allow_hundred: bool) -> int:
    try:
        value = float(token)
    except ValueError as err:
        raise PatternImportError(f"bad level: {token!r}") from err
    if allow_hundred and value > 20:
        # CSV from the 0-100 world (funscript-style csv)
        value = value * 20.0 / 100.0
    level = round(value)
    return min(20, max(0, level))


def _funscript_to_sequence(actions: list[dict[str, Any]], step: float) -> list[int]:
    """Resample funscript actions onto a fixed-step sequence (0-20 levels)."""
    try:
        return _funscript_to_sequence_inner(actions, step)
    except (AttributeError, TypeError, ValueError, KeyError) as err:
        raise PatternImportError(f"malformed funscript: {err}") from err


def _funscript_to_sequence_inner(actions: list[dict[str, Any]], step: float) -> list[int]:
    step_ms = max(50.0, float(step) * 1000.0)
    sorted_actions = sorted(actions, key=lambda item: float(item.get("at", 0)))
    end_ms = max(float(item.get("at", 0)) for item in sorted_actions)
    levels: list[int] = []
    cursor = 0.0
    pos = 0
    index = 0
    while cursor <= end_ms:
        while index < len(sorted_actions) and float(sorted_actions[index]["at"]) <= cursor:
            raw = float(sorted_actions[index].get("pos", 0))
            pos = round(min(100.0, max(0.0, raw)) * 20.0 / 100.0)
            index += 1
        levels.append(pos)
        cursor += step_ms
    if not levels:
        raise PatternImportError("funscript covers no time")
    return levels


def parse_sequence_plain(text: str) -> list[int]:
    """Parse the editor format: comma separated levels 0-20."""
    if not _SEQUENCE_RE.match(text.strip()):
        raise PatternImportError(f"not a plain sequence: {text!r}")
    levels = [int(part) for part in text.split(",")]
    if any(level > 20 for level in levels):
        raise PatternImportError("levels must be 0-20")
    return levels
