"""Button entities: save-preset.

Stop and power-off now live in the media player (stop / power button).
"""

from __future__ import annotations

import logging

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DATA_KEY
from .coordinator import ButtplugCoordinator
from .device import ButtplugDevice
from .entity import ButtplugEntity

_LOGGER = logging.getLogger(__name__)


class ButtplugSavePresetButton(ButtplugEntity, ButtonEntity):
    """Save the current pattern sequence as a named preset."""

    def __init__(
        self,
        coordinator: ButtplugCoordinator,
        device: ButtplugDevice,
        entity_description: ButtonEntityDescription,
    ) -> None:
        super().__init__(coordinator, device)
        self.entity_description = entity_description
        self._attr_unique_id = f"{device.address}_{entity_description.key}"

    async def async_press(self) -> None:
        if not self.device.custom_pattern_levels:
            _LOGGER.debug(
                "%s: nothing to save, pattern sequence is empty",
                self.device.address,
            )
            return
        self.device.add_preset(self.device.custom_pattern_levels)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up buttons for one device."""
    data: dict = hass.data[DATA_KEY][entry.entry_id]
    device: ButtplugDevice = data["device"]
    coordinator: ButtplugCoordinator = data["coordinator"]

    entities: list[ButtplugSavePresetButton] = []
    if device.supports_generated_patterns():
        entities.append(
            ButtplugSavePresetButton(
                coordinator,
                device,
                ButtonEntityDescription(
                    key="save_preset",
                    translation_key="save_preset",
                    icon="mdi:content-save",
                ),
            )
        )
    async_add_entities(entities)
