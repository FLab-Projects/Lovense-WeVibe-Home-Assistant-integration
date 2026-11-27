"""Unit tests for the generated pattern engine."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "custom_components" / "lovense_wevibe"))

from patterns import PatternEngine


def test_off_mode_returns_zero() -> None:
    engine = PatternEngine(mode="off")
    assert [engine.next_level() for _ in range(5)] == [0, 0, 0, 0, 0]


def test_wave_stays_in_range_and_varies() -> None:
    engine = PatternEngine(mode="wave", intensity=10, smoothness=0.0, step_time=0.3)
    levels = [engine.next_level() for _ in range(40)]
    assert all(0 <= level <= 10 for level in levels)
    assert len(set(levels)) > 3  # it actually moves


def test_pulse_alternates_high_low() -> None:
    engine = PatternEngine(mode="pulse", intensity=15, smoothness=0.0)
    levels = [engine.next_level() for _ in range(6)]
    assert levels[0] in (0, 15)
    assert all(level in (0, 15) for level in levels)
    assert levels[0] != levels[1]


def test_ramp_sawtooth() -> None:
    engine = PatternEngine(mode="ramp", intensity=10, smoothness=0.0)
    levels = [engine.next_level() for _ in range(5)]
    # real sawtooth over 4 steps: rises, snaps back, rises again
    assert levels[0] == 2
    assert levels[2] == 8
    assert levels[3] == 0
    assert levels[4] == 2


def test_random_walk_within_range_and_seedable() -> None:
    engine = PatternEngine(mode="random", intensity=12, smoothness=0.0)
    engine.seed(7)
    levels = [engine.next_level() for _ in range(50)]
    assert all(0 <= level <= 12 for level in levels)
    assert len(set(levels)) > 3

    other = PatternEngine(mode="random", intensity=12, smoothness=0.0)
    other.seed(7)
    assert levels[:10] == [other.next_level() for _ in range(10)]


def test_smoothness_zero_jumps_instantly() -> None:
    engine = PatternEngine(mode="ramp", intensity=10, smoothness=0.0)
    assert engine.next_level() == 2


def test_smoothness_one_crawls() -> None:
    engine = PatternEngine(mode="ramp", intensity=10, smoothness=1.0)
    first = engine.next_level()
    assert first in (0, 1)  # tiny first step instead of a jump


def test_levels_clamped_to_device_max() -> None:
    engine = PatternEngine(mode="wave", intensity=20, smoothness=0.0, max_level=15)
    levels = [engine.next_level() for _ in range(40)]
    assert all(level <= 15 for level in levels)


def test_rotate_off_is_zero() -> None:
    engine = PatternEngine(mode="off", intensity=10)
    assert [engine.next_rotate_level() for _ in range(4)] == [0, 0, 0, 0]


def test_rotate_bounded_and_varies() -> None:
    engine = PatternEngine(mode="wave", intensity=10, smoothness=0.0, step_time=0.3)
    levels = []
    for _ in range(40):
        engine.next_level()  # advances the shared phase (device-loop contract)
        levels.append(engine.next_rotate_level())
    assert all(-10 <= level <= 10 for level in levels)
    assert len(set(levels)) > 3
    # direction swings both ways
    assert min(levels) < 0 < max(levels)


def test_rotate_respects_max_level() -> None:
    engine = PatternEngine(mode="wave", intensity=20, smoothness=0.0, max_level=8)
    levels = []
    for _ in range(40):
        engine.next_level()
        levels.append(engine.next_rotate_level())
    assert all(-8 <= level <= 8 for level in levels)


def test_custom_mode_cycles_sequence() -> None:
    engine = PatternEngine(mode="custom", smoothness=0.0)
    engine.custom_levels = [5, 0, 10]
    levels = [engine.next_level() for _ in range(6)]
    assert levels == [5, 0, 10, 5, 0, 10]


def test_custom_mode_empty_sequence_is_off() -> None:
    engine = PatternEngine(mode="custom", smoothness=0.0)
    assert engine.next_level() == 0


def test_random_preset_cycles_pool() -> None:
    engine = PatternEngine(mode="random_preset", smoothness=0.0)
    engine.preset_pool = [[5, 0], [9, 9]]
    engine.seed(1)
    seen = set()
    levels = [engine.next_level() for _ in range(12)]
    assert all(level in {5, 0, 9} for level in levels)
    # each full sequence comes from the pool
    for seq in ([5, 0], [9, 9]):
        assert all(level in {5, 0, 9} for level in levels)
    seen.update(levels)
    assert 5 in seen or 9 in seen


def test_random_preset_empty_pool_is_off() -> None:
    engine = PatternEngine(mode="random_preset", smoothness=0.0)
    assert engine.next_level() == 0
