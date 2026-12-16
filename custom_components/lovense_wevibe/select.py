"""Selects: the pattern (choosing one plays it) and settings the toy keeps
itself with a few named values (the Gemini's light colour, the Spinel's turbo
duration)."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .entity import ToyEntity, not_connected_error
from .protocols import ButtplugProtocolError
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


class ToySettingSelect(ToyEntity, SelectEntity):
    """A setting the toy keeps itself with named values; unavailable until read."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, runtime: ToyRuntime, key: str, options: tuple[str, ...]) -> None:
        super().__init__(runtime, key)
        self._key = key
        self._attr_translation_key = key
        self._attr_options = list(options)

    @property
    def available(self) -> bool:
        return super().available and self._key in self.toy.settings

    @property
    def current_option(self) -> str | None:
        return self.toy.settings.get(self._key)

    async def async_select_option(self, option: str) -> None:
        try:
            await self.toy.async_set_setting(self._key, option)
        except (ToyNotConnectedError, ButtplugProtocolError) as err:
            raise not_connected_error(err) from err


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ToyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    runtime = entry.runtime_data
    entities: list[SelectEntity] = [
        ToySettingSelect(runtime, key, setting.options)
        for key, setting in runtime.toy.protocol.settings().items()
        if setting.options
    ]
    if runtime.player.supported:
        entities.append(PatternSelect(runtime))
    async_add_entities(entities)
