"""DataUpdateCoordinator: connection state + periodic battery polling."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from bleak import BleakError
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import BATTERY_INTERVAL, DOMAIN
from .device import ButtplugDevice

_LOGGER = logging.getLogger(__name__)


class ButtplugCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Polls the battery and mirrors connection state into entity data."""

    def __init__(
        self,
        hass: HomeAssistant,
        device: ButtplugDevice,
        config_entry: Any = None,
    ) -> None:
        self.device = device
        self._last_battery: int | None = None
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=f"{DOMAIN}_{device.address}",
            update_interval=timedelta(seconds=BATTERY_INTERVAL),
        )

    async def _async_update_data(self) -> dict[str, Any]:
        if not self.device.connected:
            self.device.kick_reconnect()
            # keep the last known battery so tracking continues while offline
            return self._build_data(self._last_battery)

        if self.device.protocol.battery_command() is None:
            # Brand without battery reporting (e.g. WeVibe).
            return self._build_data(None)

        battery: int | None = None
        try:
            battery = await self.device.async_get_battery()
        except (TimeoutError, BleakError) as err:
            # A single missed battery reply must not take every entity
            # unavailable for the whole poll interval; keep the last battery
            # value and retry on the next poll.
            _LOGGER.debug("%s: battery read failed: %s", self.device.address, err)
            battery = self._last_battery
        if battery is not None:
            self._last_battery = battery
        return self._build_data(battery)

    def _build_data(self, battery: int | None) -> dict[str, Any]:
        device = self.device
        return {
            "connected": device.connected,
            "battery": battery,
            "address": device.address,
            "name": device.model_name or device.adv_name or device.address,
            "model": device.model_name,
            "firmware": str(device.firmware_version) if device.firmware_version is not None else None,
        }

    def device_state_changed(self) -> None:
        """Callback from ButtplugDevice on connect/disconnect."""
        if self.data is None:
            return
        self.async_set_updated_data({**self.data, **self._build_data(self.data.get("battery"))})
