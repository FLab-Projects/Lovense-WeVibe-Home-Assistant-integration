"""Battery sensor."""

from __future__ import annotations

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import ToyEntity
from .runtime import ToyConfigEntry

PARALLEL_UPDATES = 0


class ToyBatterySensor(ToyEntity, RestoreSensor):
    """Battery level; keeps the last known value while the toy is off."""

    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def available(self) -> bool:
        return self.toy.battery is not None

    @property
    def native_value(self) -> int | None:
        return self.toy.battery

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if self.toy.battery is None and (data := await self.async_get_last_sensor_data()):
            value = data.native_value
            if isinstance(value, (int, float)):
                self.toy.battery = int(value)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ToyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    if entry.runtime_data.toy.has_battery:
        async_add_entities([ToyBatterySensor(entry.runtime_data, "battery")])
