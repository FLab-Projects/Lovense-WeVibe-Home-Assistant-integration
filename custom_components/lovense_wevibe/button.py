"""Buttons: stop, power off, save preset."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN, MAX_PRESETS
from .entity import ToyEntity, not_connected_error
from .pattern_player import PresetLimitError
from .runtime import ToyConfigEntry, ToyRuntime
from .toy import ToyNotConnectedError

PARALLEL_UPDATES = 0


class StopButton(ToyEntity, ButtonEntity):
    """Stop every output and pattern."""

    _attr_translation_key = "stop"

    def __init__(self, runtime: ToyRuntime) -> None:
        super().__init__(runtime, "stop")

    async def async_press(self) -> None:
        await self.player.async_stop()


class PowerOffButton(ToyEntity, ButtonEntity):
    """Switch the toy off."""

    _attr_translation_key = "power_off"

    def __init__(self, runtime: ToyRuntime) -> None:
        super().__init__(runtime, "power_off")

    async def async_press(self) -> None:
        await self.player.async_stop()
        try:
            await self.toy.async_power_off()
        except ToyNotConnectedError as err:
            raise not_connected_error(err) from err


class SavePresetButton(ToyEntity, ButtonEntity):
    """Save the current pattern sequence as a preset."""

    _attr_translation_key = "save_preset"

    def __init__(self, runtime: ToyRuntime) -> None:
        super().__init__(runtime, "save_preset")

    @property
    def available(self) -> bool:
        return True

    async def async_press(self) -> None:
        if not self.player.custom_levels:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="empty_sequence"
            )
        try:
            self.player.async_save_preset(self.player.custom_levels)
        except PresetLimitError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="preset_limit",
                translation_placeholders={"limit": str(MAX_PRESETS)},
            ) from err


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ToyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    runtime = entry.runtime_data
    entities: list[ButtonEntity] = [StopButton(runtime)]
    if runtime.toy.can_power_off:
        entities.append(PowerOffButton(runtime))
    if runtime.player.supported:
        entities.append(SavePresetButton(runtime))
    async_add_entities(entities)
