"""Switches: what the toy keeps itself (lights, heating), which outputs take
part in patterns, and whether patterns adapt."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_OFF, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .entity import ToyEntity, not_connected_error
from .protocols import ButtplugProtocolError
from .runtime import ToyConfigEntry, ToyRuntime
from .toy import ToyNotConnectedError

PARALLEL_UPDATES = 0

#: output type -> translation key
PATTERN_OUTPUT_KEYS = {
    "vibrate": "pattern_output_vibration",
    "rotate": "pattern_output_rotation",
    "constrict": "pattern_output_air",
    "oscillate": "pattern_output_oscillation",
}


class ToySettingSwitch(ToyEntity, SwitchEntity):
    """An on/off setting the toy keeps itself: a light, heating.

    Its state is read from the toy at every connection (and the toy may report
    a change on its own); until the toy has answered, it is unavailable.
    """

    def __init__(self, runtime: ToyRuntime, key: str) -> None:
        super().__init__(runtime, key)
        self._key = key
        self._attr_translation_key = key
        if key.startswith("light_"):
            self._attr_entity_category = EntityCategory.CONFIG

    @property
    def available(self) -> bool:
        return super().available and self._key in self.toy.settings

    @property
    def is_on(self) -> bool | None:
        return self.toy.settings.get(self._key)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_set(False)

    async def _async_set(self, on: bool) -> None:
        try:
            await self.toy.async_set_setting(self._key, on)
        except (ToyNotConnectedError, ButtplugProtocolError) as err:
            raise not_connected_error(err) from err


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
    entities: list[SwitchEntity] = [
        ToySettingSwitch(runtime, key)
        for key, setting in runtime.toy.protocol.settings().items()
        if not setting.options
    ]
    if not runtime.player.supported:
        async_add_entities(entities)
        return
    entities.append(AdaptPatternsSwitch(runtime))
    types = sorted({output[0] for output in runtime.player.pattern_outputs()})
    if len(types) > 1:  # a single output type always takes part
        entities += [
            PatternOutputSwitch(runtime, kind) for kind in types if kind in PATTERN_OUTPUT_KEYS
        ]
    async_add_entities(entities)
