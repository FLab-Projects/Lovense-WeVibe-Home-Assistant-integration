"""Text entity: the sequence looped by the 'custom' pattern mode."""

from __future__ import annotations

import contextlib
import re

from homeassistant.components.text import TextEntity, TextMode
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import DOMAIN
from .entity import ToyEntity
from .runtime import ToyConfigEntry, ToyRuntime

PARALLEL_UPDATES = 0

_SEQUENCE_RE = re.compile(r"^\s*\d{1,2}(?:\s*,\s*\d{1,2})*\s*$")


def parse_sequence(value: str, max_level: int = 20) -> list[int]:
    """Parse "5,0,10" into levels; raises ValueError on bad input."""
    if not _SEQUENCE_RE.match(value):
        raise ValueError(value)
    levels = [int(part) for part in value.split(",")]
    if any(level > max_level for level in levels):
        raise ValueError(value)
    return levels


class PatternSequenceText(ToyEntity, TextEntity, RestoreEntity):
    """Comma separated levels for the 'custom' pattern mode."""

    _attr_translation_key = "pattern_sequence"
    _attr_mode = TextMode.TEXT
    _attr_native_min = 1
    _attr_native_max = 255
    _attr_pattern = r"^\s*\d{1,2}(\s*,\s*\d{1,2})*\s*$"

    def __init__(self, runtime: ToyRuntime) -> None:
        super().__init__(runtime, "pattern_sequence")

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> str:
        return ",".join(str(level) for level in self.player.custom_levels) or "0"

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (state := await self.async_get_last_state()) is not None:
            with contextlib.suppress(ValueError):
                self.player.async_set_custom_levels(parse_sequence(state.state))

    async def async_set_value(self, value: str) -> None:
        try:
            levels = parse_sequence(value)
        except ValueError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_pattern",
                translation_placeholders={"pattern": value},
            ) from err
        self.player.async_set_custom_levels(levels)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ToyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    if entry.runtime_data.player.supported:
        async_add_entities([PatternSequenceText(entry.runtime_data)])
