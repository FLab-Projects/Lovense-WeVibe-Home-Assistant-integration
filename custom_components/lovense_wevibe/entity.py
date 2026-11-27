"""Base entity for the Buttplug integration."""

from __future__ import annotations

from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ButtplugCoordinator
from .device import ButtplugDevice


class ButtplugEntity(CoordinatorEntity[ButtplugCoordinator]):
    """Base class: device info and availability tied to the BLE connection."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: ButtplugCoordinator,
        device: ButtplugDevice,
        context: object | None = None,
    ) -> None:
        super().__init__(coordinator, context)
        self.device = device
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device.address)},
            name=device.model_name or device.adv_name or device.address,
            manufacturer="Lovense",
            model=device.model_name,
            sw_version=str(device.firmware_version)
            if device.firmware_version is not None
            else None,
            connections={(dr.CONNECTION_BLUETOOTH, device.address)},
        )

    @property
    def available(self) -> bool:
        """Available only while the GATT connection is up."""
        return (
            super().available
            and self.coordinator.data is not None
            and bool(self.coordinator.data.get("connected"))
        )
