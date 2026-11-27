"""Software pattern playback for one toy.

Drives the toy's outputs through ``Toy.async_apply_output`` (which caps,
scales and coalesces every value). Playback always stops when the link drops;
it never resumes by itself after a reconnect.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import logging
from typing import Any

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later

from .const import DOMAIN, MAX_PRESETS
from .patterns import PatternEngine
from .toy import Toy

_LOGGER = logging.getLogger(__name__)

#: outputs a generated pattern can drive
PATTERN_OUTPUT_TYPES = ("vibrate", "rotate", "constrict", "oscillate")
#: playable built-in modes (cycled by next/previous without presets)
BUILTIN_MODES = ("wave", "pulse", "ramp", "random")

DEFAULT_INTENSITY = 10.0
DEFAULT_SPEED = 1.0
DEFAULT_SMOOTHNESS = 50.0


class PresetLimitError(Exception):
    """No room for another auto-named preset."""


class PatternPlayer:
    """Generated patterns, one-shot sequences, timers and presets."""

    def __init__(self, hass: HomeAssistant, toy: Toy) -> None:
        self.hass = hass
        self.toy = toy
        self.mode = "off"
        self.paused = False
        self.intensity = DEFAULT_INTENSITY
        self.speed = DEFAULT_SPEED
        self.smoothness = DEFAULT_SMOOTHNESS  # percent
        self.custom_levels: list[int] = []
        self.presets: list[dict[str, Any]] = []
        self.current_preset: str | None = None
        self._outputs_enabled: dict[str, bool] = {}
        self._engine: PatternEngine | None = None
        self._loop_task: asyncio.Task[None] | None = None
        self._sequence_task: asyncio.Task[None] | None = None
        self._timer_unsub: CALLBACK_TYPE | None = None
        #: persistence hook for presets
        self.on_presets_changed: Callable[[], None] | None = None
        self._unsub: CALLBACK_TYPE | None = None

    @callback
    def async_start(self) -> None:
        self._unsub = self.toy.async_add_link_lost_listener(self._async_on_link_lost)

    @callback
    def async_shutdown(self) -> None:
        if self._unsub is not None:
            self._unsub()
            self._unsub = None
        self._cancel_tasks()

    # -- capabilities ----------------------------------------------------------

    @property
    def supported(self) -> bool:
        return any(output["type"] == "vibrate" for output in self.toy.outputs)

    def pattern_outputs(self) -> list[tuple[str, int, int]]:
        """(type, index, max) of outputs a pattern can drive."""
        result = []
        for output in self.toy.level_outputs:
            if output["type"] in PATTERN_OUTPUT_TYPES:
                _low, high = self.toy.user_range(output["type"], int(output["index"]))
                result.append((output["type"], int(output["index"]), high))
        return result

    def max_vibrate_level(self) -> int:
        for output_type, _index, high in self.pattern_outputs():
            if output_type == "vibrate":
                return high
        return 0

    def output_enabled(self, output_type: str) -> bool:
        return self._outputs_enabled.get(output_type, True)

    # -- state -------------------------------------------------------------------

    @property
    def playing(self) -> bool:
        return self.mode != "off"

    @property
    def position_s(self) -> float | None:
        if self._engine is None or not self.playing:
            return None
        return round(self._engine.step_index * self.speed, 1)

    @property
    def duration_s(self) -> float | None:
        if self.mode == "custom" and self.custom_levels:
            return round(len(self.custom_levels) * self.speed, 1)
        if self.mode == "random_preset" and self._engine is not None:
            return round(len(self._engine.custom_levels) * self.speed, 1)
        return None

    @callback
    def _changed(self) -> None:
        self.toy.async_notify()

    @callback
    def _cancel_tasks(self) -> None:
        for task in (self._loop_task, self._sequence_task):
            if task is not None and not task.done():
                task.cancel()
        self._loop_task = self._sequence_task = None
        self._cancel_timer()

    @callback
    def _cancel_timer(self) -> None:
        if self._timer_unsub is not None:
            self._timer_unsub()
            self._timer_unsub = None

    @callback
    def _async_on_link_lost(self) -> None:
        self._cancel_tasks()
        self.mode = "off"
        self.paused = False

    # -- control -------------------------------------------------------------------

    @callback
    def async_stop_patterns(self) -> None:
        """Stop pattern playback (outputs keep their last value)."""
        if self._loop_task is not None and not self._loop_task.done():
            self._loop_task.cancel()
        if self._sequence_task is not None and not self._sequence_task.done():
            self._sequence_task.cancel()
        self._loop_task = self._sequence_task = None
        if self.mode != "off" or self.paused:
            self.mode = "off"
            self.paused = False
            self._changed()

    async def async_stop(self) -> None:
        """Stop patterns, timers and every output."""
        self._cancel_tasks()
        self.mode = "off"
        self.paused = False
        await self.toy.async_stop_all()

    @callback
    def async_set_mode(self, mode: str) -> None:
        if mode == "off":
            self.async_stop_patterns()
            return
        self.toy.require_link()
        if self._sequence_task is not None and not self._sequence_task.done():
            self._sequence_task.cancel()
        self.mode = mode
        self.paused = False
        self._ensure_loop()
        self._changed()

    @callback
    def async_set_paused(self, paused: bool) -> None:
        self.paused = bool(paused)
        self._changed()

    @callback
    def async_set_intensity(self, value: float) -> None:
        self.intensity = float(value)
        self._changed()

    @callback
    def async_set_speed(self, value: float) -> None:
        self.speed = float(value)
        self._changed()

    @callback
    def async_set_smoothness(self, percent: float) -> None:
        self.smoothness = float(percent)
        self._changed()

    @callback
    def async_set_output_enabled(self, output_type: str, enabled: bool) -> None:
        self._outputs_enabled[output_type] = bool(enabled)
        if not enabled and self.playing:
            for kind, index, _high in self.pattern_outputs():
                if kind == output_type:
                    self.toy.async_apply_output(kind, index, 0)
        self._changed()

    @callback
    def async_set_custom_levels(self, levels: list[int]) -> None:
        self.custom_levels = [int(level) for level in levels]
        self._changed()

    @callback
    def async_play_sequence(self, levels: list[int], step: float) -> None:
        """Play a sequence once on the first vibrator, then stop."""
        self.toy.require_link()
        self.async_stop_patterns()
        self._sequence_task = self.hass.async_create_background_task(
            self._async_sequence(levels, step), f"{DOMAIN} sequence {self.toy.address}"
        )

    async def async_vibrate_for(self, level: float, minutes: float) -> None:
        """Static vibration that stops automatically after N minutes."""
        self.async_stop_patterns()
        self._cancel_timer()
        vibrator = self._first_vibrator()
        if vibrator is None:
            return
        self.toy.async_set_level("vibrate", vibrator, level)

        @callback
        def _time_up(_now: Any) -> None:
            self._timer_unsub = None
            self.hass.async_create_task(self.async_stop(), f"{DOMAIN} timer stop")

        self._timer_unsub = async_call_later(self.hass, minutes * 60.0, _time_up)

    def _first_vibrator(self) -> int | None:
        for output in self.toy.level_outputs:
            if output["type"] == "vibrate":
                return int(output["index"])
        return None

    # -- presets -------------------------------------------------------------------

    @callback
    def async_load_presets(self, presets: list[dict[str, Any]]) -> None:
        self.presets = [
            {"name": str(item["name"]), "levels": [int(x) for x in item["levels"]]}
            for item in presets
        ]

    def preset_names(self) -> list[str]:
        return [item["name"] for item in self.presets]

    @callback
    def async_save_preset(self, levels: list[int], name: str | None = None) -> str:
        """Save a sequence; a known name is overwritten, no name auto-numbers."""
        levels = [int(x) for x in levels]
        if name:
            name = name.strip()[:40]
            for item in self.presets:
                if item["name"] == name:
                    item["levels"] = levels
                    break
            else:
                self.presets.append({"name": name, "levels": levels})
        else:
            if len(self.presets) >= MAX_PRESETS:
                raise PresetLimitError(MAX_PRESETS)
            used = set(self.preset_names())
            number = 1
            while f"Preset {number}" in used:
                number += 1
            name = f"Preset {number}"
            self.presets.append({"name": name, "levels": levels})
        if self.on_presets_changed is not None:
            self.on_presets_changed()
        self._changed()
        return name

    @callback
    def async_play_preset(self, name: str) -> bool:
        for item in self.presets:
            if item["name"] == name:
                self.custom_levels = list(item["levels"])
                self.current_preset = name
                self.async_set_mode("custom")
                return True
        return False

    @callback
    def async_skip(self, direction: int) -> None:
        """Next/previous preset; built-in modes when there are < 2 presets."""
        names = self.preset_names()
        if len(names) >= 2:
            try:
                index = names.index(self.current_preset)  # type: ignore[arg-type]
            except ValueError:
                index = -1 if direction > 0 else 0
            self.async_play_preset(names[(index + direction) % len(names)])
            return
        try:
            index = BUILTIN_MODES.index(self.mode)
        except ValueError:
            index = -1 if direction > 0 else 0
        self.async_set_mode(BUILTIN_MODES[(index + direction) % len(BUILTIN_MODES)])

    # -- loops -----------------------------------------------------------------------

    @callback
    def _ensure_loop(self) -> None:
        if self._loop_task is None or self._loop_task.done():
            self._loop_task = self.hass.async_create_background_task(
                self._async_loop(), f"{DOMAIN} pattern {self.toy.address}"
            )

    async def _async_loop(self) -> None:
        engine = PatternEngine(max_level=self.max_vibrate_level())
        self._engine = engine
        paused_zeroed = False
        try:
            while self.toy.connected and self.mode != "off":
                if engine.mode != self.mode:
                    engine.mode = self.mode  # type: ignore[assignment]
                    engine.step_index = 0
                engine.max_level = self.max_vibrate_level()
                engine.paused = self.paused
                engine.intensity = self.intensity
                engine.smoothness = self.smoothness / 100.0
                engine.step_time = self.speed
                engine.custom_levels = self.custom_levels
                engine.preset_pool = [item["levels"] for item in self.presets]

                if self.paused:
                    if not paused_zeroed:
                        for output_type, index, _high in self.pattern_outputs():
                            self.toy.async_apply_output(output_type, index, 0)
                        paused_zeroed = True
                    await asyncio.sleep(0.1)
                    continue
                paused_zeroed = False

                vib_max = max(1, self.max_vibrate_level())
                level = engine.next_level()
                rotate_level = engine.next_rotate_level()
                for output_type, index, high in self.pattern_outputs():
                    if not self.output_enabled(output_type) or high <= 0:
                        continue
                    if output_type == "vibrate":
                        value = level
                    elif output_type == "rotate":
                        value = round(rotate_level * high / vib_max)
                    else:
                        value = round(level * high / vib_max)
                    self.toy.async_apply_output(output_type, index, value)
                await asyncio.sleep(engine.step_time)
        finally:
            self._engine = None

    async def _async_sequence(self, levels: list[int], step: float) -> None:
        vibrator = self._first_vibrator()
        if vibrator is None:
            return
        for level in levels:
            if not self.toy.connected:
                return
            self.toy.async_apply_output("vibrate", vibrator, level)
            await asyncio.sleep(step)
        await self.toy.async_stop_all()
