"""Sensor entities: battery, model and firmware."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import DATA_KEY, DOMAIN
from .coordinator import ButtplugCoordinator
from .device import ButtplugDevice
from .entity import ButtplugEntity
from .services import register_services


class ButtplugSensor(ButtplugEntity, SensorEntity):
    """Sensor reading its value from coordinator data."""

    def __init__(
        self,
        coordinator: ButtplugCoordinator,
        device: ButtplugDevice,
        entity_description: SensorEntityDescription,
    ) -> None:
        super().__init__(coordinator, device)
        self.entity_description = entity_description
        self._attr_unique_id = f"{device.address}_{entity_description.key}"


class ButtplugBatterySensor(ButtplugSensor, RestoreEntity):
    """Battery percentage polled with the Battery; command.

    Always available and keeps its last value (also across HA restarts) so
    charge tracking in HA keeps working while the toy is switched off.
    """

    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _restored: int | None = None

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> int | None:
        if self.coordinator.data is not None:
            battery = self.coordinator.data.get("battery")
            if battery is not None:
                return battery
        return self._restored

    async def async_added_to_hass(self) -> None:
        """Restore the last known battery level."""
        await super().async_added_to_hass()
        if (last_state := await self.async_get_last_state()) is not None:
            try:
                self._restored = int(float(last_state.state))
            except (TypeError, ValueError):
                self._restored = None


class ButtplugModelSensor(ButtplugSensor):
    """Resolved model name from the DeviceType; reply."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self) -> str | None:
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get("model")


class ButtplugFirmwareSensor(ButtplugSensor):
    """Firmware version from the DeviceType; reply."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self) -> str | None:
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get("firmware")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up sensors for one device."""
    data: dict = hass.data[DATA_KEY][entry.entry_id]
    device: ButtplugDevice = data["device"]
    coordinator: ButtplugCoordinator = data["coordinator"]

    # Entity services must be registered from platform context (new HA uses
    # the current EntityPlatform; old HA used a module-level helper).
    if "_pattern_service" not in hass.data.setdefault(DOMAIN, {}):
        register_services(hass)
        hass.data[DOMAIN]["_pattern_service"] = True

    entities: list[ButtplugSensor] = [
        ButtplugModelSensor(
            coordinator,
            device,
            SensorEntityDescription(
                key="model",
                translation_key="model",
                icon="mdi:information-outline",
            ),
        ),
    ]
    if device.protocol.battery_command() is not None:
        entities.append(
            ButtplugBatterySensor(
                coordinator,
                device,
                SensorEntityDescription(
                    key="battery",
                    translation_key="battery",
                    icon="mdi:battery",
                ),
            )
        )
    if device.protocol.identifies_device:
        entities.append(
            ButtplugFirmwareSensor(
                coordinator,
                device,
                SensorEntityDescription(
                    key="firmware",
                    translation_key="firmware",
                    icon="mdi:information-outline",
                ),
            )
        )
    async_add_entities(entities)
