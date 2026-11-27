"""Select entity: pick a pattern from the library (starts playing it)."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .entity import ToyEntity, not_connected_error
from .runtime import ToyConfigEntry, ToyRuntime
from .toy import ToyNotConnectedError

PARALLEL_UPDATES = 0


class PatternSelect(ToyEntity, SelectEntity):
    """The current pattern; choosing one plays it."""

    _attr_translation_key = "pattern"

    def __init__(self, runtime: ToyRuntime) -> None:
        super().__init__(runtime, "pattern")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.player.library.async_add_listener(self.async_write_ha_state))

    @property
    def options(self) -> list[str]:
        return self.player.library.names()

    @property
    def current_option(self) -> str | None:
        item = self.player.item
        return item.name if item is not None else None

    async def async_select_option(self, option: str) -> None:
        item = self.player.library.find(option)
        if item is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_pattern",
                translation_placeholders={"pattern": option},
            )
        try:
            self.player.async_play(item)
        except ToyNotConnectedError as err:
            raise not_connected_error(err) from err


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ToyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    if entry.runtime_data.player.supported:
        async_add_entities([PatternSelect(entry.runtime_data)])
