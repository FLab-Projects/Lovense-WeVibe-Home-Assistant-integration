"""Diagnostics for the Buttplug integration (downloadable from the HA UI)."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DATA_KEY
from .coordinator import ButtplugCoordinator
from .device import ButtplugDevice


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a configured device."""
    data: dict = hass.data.get(DATA_KEY, {}).get(entry.entry_id, {})
    device: ButtplugDevice | None = data.get("device")
    coordinator: ButtplugCoordinator | None = data.get("coordinator")

    if device is None:
        return {"entry": entry.as_dict(), "error": "no runtime data"}

    return {
        "entry": entry.as_dict(),
        "device": {
            "address": device.address,
            "advertised_name": device.adv_name,
            "brand": device.brand,
            "connected": device.connected,
            "model_name": device.model_name,
            "model_letter": device.protocol.model_letter,
            "variant": device.protocol.variant,
            "firmware_version": device.firmware_version,
            "device_mac": device.mac_address,
            "position_time_s": device.position_time_s,
            "definition": device.definition,
            "last_write_ago_s": device.last_write_ago_s,
            "command_history": device.command_history,
        },
        "coordinator": coordinator.data if coordinator is not None else None,
    }
