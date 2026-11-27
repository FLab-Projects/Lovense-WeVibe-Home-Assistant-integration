"""Switches: which outputs take part in generated patterns."""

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


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ToyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    runtime = entry.runtime_data
    types = sorted({kind for kind, _index, _high in runtime.player.pattern_outputs()})
    if len(types) < 2:
        return  # a single output type always takes part
    async_add_entities(
        PatternOutputSwitch(runtime, kind) for kind in types if kind in PATTERN_OUTPUT_KEYS
    )
