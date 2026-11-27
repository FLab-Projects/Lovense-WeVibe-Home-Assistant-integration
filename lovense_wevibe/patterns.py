"""Generated vibration patterns: modes, smoothing and level calculation.

Pure logic without Home Assistant imports; the device layer ticks the engine
every step_time seconds and writes the returned level to feature 0.
"""

from __future__ import annotations

import math
import random
from typing import Literal

PatternMode = Literal[
    "off", "wave", "pulse", "ramp", "random", "custom", "random_preset"
]

MODES: tuple[PatternMode, ...] = (
    "off",
    "wave",
    "pulse",
    "ramp",
    "random",
    "custom",
    "random_preset",
)


class PatternEngine:
    """Produces the next vibration level for a generated pattern.

    Smoothness (0..1) controls how gradually the current level approaches the
    target: 0 jumps instantly, 1 crawls one step at a time. Intensity caps the
    level; max_level clamps it to the device's range (0-20 Lovense, 0-15
    WeVibe).
    """

    def __init__(
        self,
        mode: PatternMode = "off",
        intensity: float = 10.0,
        smoothness: float = 0.5,
        max_level: int = 20,
        step_time: float = 1.0,
    ) -> None:
        self.mode: PatternMode = mode
        self.intensity = float(intensity)
        self.smoothness = min(1.0, max(0.0, float(smoothness)))
        self.max_level = max_level
        self.step_time = step_time
        self._phase = 0.0
        self._pulse_high = True
        self._current = 0.0
        self._target = 0.0
        self._rot_current = 0.0
        self._rot_target = 0.0
        self._rng = random.Random()
        self.custom_levels: list[int] = []
        self._custom_index = 0
        #: saved sequences for the "random preset" mode
        self.preset_pool: list[list[int]] = []
        self.paused = False
        self.step_index = 0

    def seed(self, value: int) -> None:
        """Seed the random mode (tests/deterministic demos)."""
        self._rng.seed(value)

    def _new_target(self) -> None:
        if self.mode == "wave":
            sine = (math.sin(self._phase * 1.2) + 1.0) / 2.0
            self._target = sine * self.intensity
        elif self.mode == "pulse":
            self._pulse_high = not self._pulse_high
            self._target = self.intensity if self._pulse_high else 0.0
        elif self.mode == "ramp":
            # real sawtooth: linear rise over 4 steps, then snap to 0
            period = max(0.05, 4.0 * self.step_time)
            self._target = ((self._phase % period) / period) * self.intensity
        elif self.mode == "random":
            # random walk within [0, intensity]
            delta = self._rng.uniform(-0.4, 0.4) * self.intensity
            self._target = min(self.intensity, max(0.0, self._current + delta))
        elif self.mode in ("custom", "random_preset"):
            if (
                self._custom_index == 0
                and self.mode == "random_preset"
                and self.preset_pool
            ):
                # each full cycle picks another saved sequence at random
                self.custom_levels = list(self._rng.choice(self.preset_pool))
            if self.custom_levels:
                self._target = float(self.custom_levels[self._custom_index])
                self._custom_index = (self._custom_index + 1) % len(
                    self.custom_levels
                )
            else:
                self._target = 0.0
        else:  # off
            self._target = 0.0

    def _new_rotate_target(self) -> None:
        # rotation always follows a sine wave centered on zero: the direction
        # swings smoothly between clockwise and counter-clockwise.
        self._rot_target = math.sin(self._phase * 1.2) * self.intensity

    def next_level(self) -> int:
        """Next vibration level (0..max_level), call once per step.

        Advances the shared phase, so the device loop must call this before
        next_rotate_level(). While paused the phase freezes.
        """
        if self.mode == "off":
            self._current = 0.0
            return 0
        if self.paused:
            return min(self.max_level, max(0, round(self._current)))
        self._phase += self.step_time
        self.step_index += 1
        if abs(self._target - self._current) <= 0.5:
            self._new_target()
        # smoothness 0 -> jump instantly, 1 -> crawl at 5% per tick
        fraction = max(0.05, 1.0 - self.smoothness)
        if fraction >= 1.0:
            self._current = self._target
        else:
            self._current += (self._target - self._current) * fraction
        level = round(self._current)
        return min(self.max_level, max(0, level))

    def next_rotate_level(self) -> int:
        """Next rotation level (-max_level..max_level), one per step.

        Devices without rotation simply never call this.
        """
        if self.mode == "off":
            self._rot_current = 0.0
            return 0
        if self.paused:
            return min(self.max_level, max(-self.max_level, round(self._rot_current)))
        if abs(self._rot_target - self._rot_current) <= 0.5:
            self._new_rotate_target()
        fraction = max(0.05, 1.0 - self.smoothness)
        if fraction >= 1.0:
            self._rot_current = self._rot_target
        else:
            self._rot_current += (self._rot_target - self._rot_current) * fraction
        level = round(self._rot_current)
        return min(self.max_level, max(-self.max_level, level))
