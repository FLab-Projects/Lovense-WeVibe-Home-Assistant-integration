#!/usr/bin/env python3
"""Generate the built-in pattern pack: 100 original, deterministic patterns.

10 categories x 10 patterns, all authored by the generator (no third-party
content): the pack ships under patterns/community_pack.json and can be loaded
into Home Assistant with tools/import_community_pattern.py --catalog.

Run: python3 tools/generate_pattern_pack.py
"""

from __future__ import annotations

import json
import math
import random
from pathlib import Path

STEPS = 20
OUT = Path(__file__).resolve().parent.parent / "patterns" / "community_pack.json"


def _clip(level: float) -> int:
    return min(20, max(0, round(level)))


def wave(seed: int, variant: int) -> list[int]:
    period = 4 + (variant % 5) * 2          # 4..12 steps per cycle
    amplitude = 6 + (variant * 3) % 15      # 6..20
    center = amplitude / 2 + (variant % 4)
    return [
        _clip(center + math.sin(2 * math.pi * i / period) * amplitude / 2)
        for i in range(STEPS)
    ]


def pulse(seed: int, variant: int) -> list[int]:
    on = 2 + variant % 5
    off = 2 + (variant * 2) % 4
    level = 8 + (variant * 5) % 13
    return [level if (i % (on + off)) < on else 0 for i in range(STEPS)]


def ramp(seed: int, variant: int) -> list[int]:
    period = 3 + variant % 4
    peak = 10 + (variant * 3) % 11
    return [_clip(peak * ((i % period) / max(1, period - 1))) for i in range(STEPS)]


def swell(seed: int, variant: int) -> list[int]:
    rng = random.Random(f"swell-{seed}-{variant}")
    level = rng.randint(0, 20)
    return [
        _clip(level + math.sin(math.pi * i / (STEPS - 1)) * rng.uniform(4, 14))
        for i in range(STEPS)
    ]


def tease(seed: int, variant: int) -> list[int]:
    rng = random.Random(f"tease-{seed}-{variant}")
    level = 10 + variant % 9
    out: list[int] = []
    for i in range(STEPS):
        out.append(level if rng.random() < 0.35 else 0)
    return out


def edge(seed: int, variant: int) -> list[int]:
    peak = 14 + variant % 7
    steps_up = 5 + variant % 6
    return [_clip(peak * min(1.0, i / steps_up) * (0.6 if i % 6 == 5 else 1.0)) for i in range(STEPS)]


def walk(seed: int, variant: int) -> list[int]:
    rng = random.Random(f"walk-{seed}-{variant}")
    level = rng.randint(2, 12)
    out: list[int] = []
    for _ in range(STEPS):
        level = min(20, max(0, level + rng.randint(-4, 4)))
        out.append(level)
    return out


def combo(seed: int, variant: int) -> list[int]:
    first = wave(seed, variant)
    second = pulse(seed, 9 - variant)
    return first[: STEPS // 2] + second[STEPS // 2 :]


def stairs(seed: int, variant: int) -> list[int]:
    base = 3 + variant % 6
    step = 2 + variant % 5
    return [_clip(base + (i % 7) * step) for i in range(STEPS)]


def ambient(seed: int, variant: int) -> list[int]:
    rng = random.Random(f"ambient-{seed}-{variant}")
    level = 3 + variant % 6
    out: list[int] = []
    for _ in range(STEPS):
        level = min(8, max(1, level + rng.randint(-1, 1)))
        out.append(level)
    return out


CATEGORIES = [
    ("Wave", wave),
    ("Pulse", pulse),
    ("Ramp", ramp),
    ("Swell", swell),
    ("Tease", tease),
    ("Edge", edge),
    ("Drift", walk),
    ("Combo", combo),
    ("Stairs", stairs),
    ("Ambient", ambient),
]


def main() -> None:
    patterns = []
    for index in range(100):
        category, generator = CATEGORIES[index // 10]
        variant = index % 10
        levels = generator(index, variant)
        patterns.append(
            {"name": f"{category} {index + 1:02d}", "levels": levels}
        )
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(
        json.dumps({"version": 1, "patterns": patterns}, indent=2) + "\n"
    )
    print(f"wrote {OUT} ({len(patterns)} patterns)")


if __name__ == "__main__":
    main()
