"""Buttons: stop, power off, save the typed sequence as a pattern."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .entity import ToyEntity, not_connected_error
from .library import MAX_USER_PATTERNS, LibraryFullError
from .pattern_model import from_levels
from .pattern_player import SEQUENCE_STEP_MS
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


class SavePatternButton(ToyEntity, ButtonEntity):
    """Save the typed pattern sequence into the library."""

    _attr_translation_key = "save_pattern"

    def __init__(self, runtime: ToyRuntime) -> None:
        super().__init__(runtime, "save_pattern")

    @property
    def available(self) -> bool:
        return True

    async def async_press(self) -> None:
        if not self.player.custom_levels:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="empty_sequence"
            )
        library = self.player.library
        name = library.label("pattern_name", "my_pattern", "My pattern")
        pattern = from_levels(self.player.custom_levels, SEQUENCE_STEP_MS, name=name)
        try:
            item = library.async_save(pattern)
        except LibraryFullError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="library_full",
                translation_placeholders={"limit": str(MAX_USER_PATTERNS)},
            ) from err
        self.player.item = item
        self.toy.async_notify()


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
        entities.append(SavePatternButton(runtime))
    async_add_entities(entities)
