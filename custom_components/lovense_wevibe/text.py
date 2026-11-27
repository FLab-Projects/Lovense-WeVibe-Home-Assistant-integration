"""Text entity: custom pattern sequence for the 'custom' pattern mode."""

from __future__ import annotations

import re

from homeassistant.components.text import TextEntity, TextEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DATA_KEY
from .coordinator import ButtplugCoordinator
from .device import ButtplugDevice
from .entity import ButtplugEntity

_PATTERN_RE = re.compile(r"^\s*\d{1,2}(?:\s*,\s*\d{1,2})*\s*$")


def parse_pattern_sequence(value: str) -> list[int]:
    """Parse "5,0,10" into levels; raises ValueError on bad input."""
    if not _PATTERN_RE.match(value):
        raise ValueError(f"invalid pattern sequence: {value!r}")
    levels = [int(part) for part in value.split(",")]
    if any(level > 20 for level in levels):
        raise ValueError(f"pattern levels must be 0-20, got {value!r}")
    return levels


class ButtplugPatternSequenceText(ButtplugEntity, TextEntity):
    """Comma separated levels looped by the 'custom' pattern mode."""

    _attr_native_min = 1
    _attr_native_max = 64
    _attr_pattern = r"[0-9,\s]*"
    _attr_mode = "text"

    def __init__(
        self,
        coordinator: ButtplugCoordinator,
        device: ButtplugDevice,
        entity_description: TextEntityDescription,
    ) -> None:
        super().__init__(coordinator, device)
        self.entity_description = entity_description
        self._attr_unique_id = f"{device.address}_pattern_sequence"
        self._attr_native_value = self._levels_to_text(
            device.custom_pattern_levels
        )

    @staticmethod
    def _levels_to_text(levels: list[int]) -> str:
        # never empty: real HA TextEntity raises when len(value) < min
        return ",".join(str(level) for level in levels) or "0"

    async def async_added_to_hass(self) -> None:
        """Sync the text value when a preset loads a different sequence."""
        await super().async_added_to_hass()
        self.device.set_custom_pattern_callback(self._on_custom_changed)

    def _on_custom_changed(self, levels: list[int]) -> None:
        value = self._levels_to_text(levels)
        if self._attr_native_value != value:
            self._attr_native_value = value
            self.async_write_ha_state()

    async def async_will_remove_from_hass(self) -> None:
        self.device.set_custom_pattern_callback(None)
        await super().async_will_remove_from_hass()

    async def async_set_value(self, value: str) -> None:
        """Parse and store the sequence on the device."""
        self.device.set_custom_pattern(parse_pattern_sequence(value))
        self._attr_native_value = value
        self.async_write_ha_state()


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the pattern-sequence text entity (devices with vibration)."""
    data: dict = hass.data[DATA_KEY][entry.entry_id]
    device: ButtplugDevice = data["device"]
    coordinator: ButtplugCoordinator = data["coordinator"]

    if not device.supports_generated_patterns():
        return
    async_add_entities(
        [
            ButtplugPatternSequenceText(
                coordinator,
                device,
                TextEntityDescription(
                    key="pattern_sequence",
                    translation_key="pattern_sequence",
                    icon="mdi:format-list-numbered",
                ),
            )
        ]
    )
