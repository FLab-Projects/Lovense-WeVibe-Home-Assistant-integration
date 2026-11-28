"""Switches: which outputs take part in patterns, and whether patterns adapt."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_OFF, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .entity import ToyEntity
from .runtime import ToyConfigEntry, ToyRuntime

PARALLEL_UPDATES = 0

#: output type -> translation key
PATTERN_OUTPUT_KEYS = {
    "vibrate": "pattern_output_vibration",
    "rotate": "pattern_output_rotation",
    "constrict": "pattern_output_air",
    "oscillate": "pattern_output_oscillation",
}


class PatternOutputSwitch(ToyEntity, SwitchEntity, RestoreEntity):
    """Include or exclude one output type from generated patterns."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, runtime: ToyRuntime, output_type: str) -> None:
        super().__init__(runtime, f"pattern_{output_type}")
        self._output_type = output_type
        self._attr_translation_key = PATTERN_OUTPUT_KEYS[output_type]

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return self.player.output_enabled(self._output_type)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (state := await self.async_get_last_state()) is not None:
            self.player.async_set_output_enabled(self._output_type, state.state != STATE_OFF)

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.player.async_set_output_enabled(self._output_type, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.player.async_set_output_enabled(self._output_type, False)


class AdaptPatternsSwitch(ToyEntity, SwitchEntity, RestoreEntity):
    """Fit patterns to this toy's outputs (see channels.py) or play them as written."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "adapt_patterns"

    def __init__(self, runtime: ToyRuntime) -> None:
        super().__init__(runtime, "adapt_patterns")

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return self.player.adapt

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (state := await self.async_get_last_state()) is not None:
            self.player.async_set_adapt(state.state != STATE_OFF)

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.player.async_set_adapt(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.player.async_set_adapt(False)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ToyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    runtime = entry.runtime_data
    if not runtime.player.supported:
        return
    entities: list[SwitchEntity] = [AdaptPatternsSwitch(runtime)]
    types = sorted({output[0] for output in runtime.player.pattern_outputs()})
    if len(types) > 1:  # a single output type always takes part
        entities += [
            PatternOutputSwitch(runtime, kind) for kind in types if kind in PATTERN_OUTPUT_KEYS
        ]
    async_add_entities(entities)
