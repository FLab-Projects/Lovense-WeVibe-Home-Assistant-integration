"""Binary sensor: connection state (for automations like "device turned on")."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DATA_KEY
from .coordinator import ButtplugCoordinator
from .device import ButtplugDevice
from .entity import ButtplugEntity


class ButtplugConnectedBinarySensor(ButtplugEntity, BinarySensorEntity):
    """On while the GATT connection to the toy is up."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(
        self,
        coordinator: ButtplugCoordinator,
        device: ButtplugDevice,
        entity_description: BinarySensorEntityDescription,
    ) -> None:
        super().__init__(coordinator, device)
        self.entity_description = entity_description
        self._attr_unique_id = f"{device.address}_connected"

    @property
    def available(self) -> bool:
        # A connectivity sensor must show Off (not "unavailable") when the
        # device disconnects — otherwise automations cannot trigger on it.
        return True

    @property
    def is_on(self) -> bool:
        if self.coordinator.data is None:
            return False
        return bool(self.coordinator.data.get("connected"))


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the connectivity binary sensor."""
    data: dict = hass.data[DATA_KEY][entry.entry_id]
    device: ButtplugDevice = data["device"]
    coordinator: ButtplugCoordinator = data["coordinator"]

    async_add_entities(
        [
            ButtplugConnectedBinarySensor(
                coordinator,
                device,
                BinarySensorEntityDescription(
                    key="connected",
                    translation_key="connected",
                    device_class=BinarySensorDeviceClass.CONNECTIVITY,
                ),
            )
        ]
    )
