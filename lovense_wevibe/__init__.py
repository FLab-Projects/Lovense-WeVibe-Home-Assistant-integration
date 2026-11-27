"""Buttplug integration for Home Assistant: toys over HA Bluetooth."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from bleak import BleakError
from bleak.exc import BleakDeviceNotFoundError
from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import (
    BluetoothChange,
    BluetoothScanningMode,
    BluetoothServiceInfoBleak,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady

from .const import (
    CONF_BRAND,
    CONF_MAX_LEVEL,
    DATA_KEY,
    DEFAULT_MAX_LEVEL,
    DOMAIN,
    MANUFACTURER_DATA,
    MANUFACTURER_ID,
)
from .coordinator import ButtplugCoordinator
from .device import ButtplugDevice
from .server import ButtplugLegacyWebSocketView, ButtplugWebSocketView
from .storage import ButtplugStore

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.BUTTON,
    Platform.SWITCH,
    Platform.TEXT,
    Platform.MEDIA_PLAYER,
]

LOVENSE_MATCHERS = [
    {"local_name": "LVS-*"},
    {"local_name": "LOVE-*"},
    {"manufacturer_id": MANUFACTURER_ID, "manufacturer_data_start": MANUFACTURER_DATA},
]


def _advertisement_matchers(device: ButtplugDevice) -> list[dict[str, Any]]:
    """Matchers that will re-see this device's advertisements."""
    if device.brand.startswith("wevibe") and device.adv_name:
        # WeVibe devices advertise their exact model name.
        return [{"local_name": device.adv_name}]
    matchers = list(LOVENSE_MATCHERS)
    if device.resolved_service_uuid is not None:
        # After the first connect we know the device's GATT service: match
        # advertisements that carry only that service UUID (older Lovense).
        matchers.append({"service_uuid": device.resolved_service_uuid})
    return matchers


def _make_advertisement_callback(device: ButtplugDevice):
    """Kick a reconnect whenever the device's address is seen again."""

    @callback
    def _advertisement_callback(
        service_info: BluetoothServiceInfoBleak, change: BluetoothChange
    ) -> None:
        if service_info.address == device.address:
            device.kick_reconnect()

    return _advertisement_callback


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Connect to the device, identify it and set up platforms."""
    address: str = entry.data[CONF_ADDRESS]
    adv_name: str | None = entry.data.get("device_name")
    brand: str = entry.data.get(CONF_BRAND, "lovense")

    device = ButtplugDevice(hass, address, adv_name, brand)
    device.max_level = int(entry.options.get(CONF_MAX_LEVEL, DEFAULT_MAX_LEVEL))

    # persisted pattern presets (.storage) survive restarts
    store = await ButtplugStore.create(hass)
    device.set_presets(await store.load_presets(entry.entry_id))

    def _persist_presets() -> None:
        hass.async_create_task(
            store.save_presets(entry.entry_id, device.presets)
        )

    entry.async_on_unload(device.add_presets_saved_listener(_persist_presets))

    coordinator = ButtplugCoordinator(hass, device, entry)
    device.set_state_callback(coordinator.device_state_changed)

    try:
        await asyncio.wait_for(device.async_connect(), timeout=30)
    except TimeoutError as err:
        await device.async_shutdown()
        raise ConfigEntryNotReady(f"connect to {address} timed out") from err
    except (BleakError, BleakDeviceNotFoundError) as err:
        await device.async_shutdown()
        raise ConfigEntryNotReady(f"could not connect to {address}: {err}") from err

    hass.data.setdefault(DATA_KEY, {})[entry.entry_id] = {
        "device": device,
        "coordinator": coordinator,
    }

    await coordinator.async_config_entry_first_refresh()

    # Register reconnect kicks on new advertisements (local and proxy scanners).
    callback_fn = _make_advertisement_callback(device)
    for matcher in _advertisement_matchers(device):
        unregister_fn = bluetooth.async_register_callback(
            hass,
            callback_fn,
            matcher,
            BluetoothScanningMode.ACTIVE,
        )
        # Register each cleanup callable individually: async_on_unload expects
        # coroutine functions/sync callables, not lambdas returning lists.
        entry.async_on_unload(unregister_fn)

    hass.data.setdefault(DOMAIN, {})
    if "_server" not in hass.data[DOMAIN]:
        # Raw Buttplug-protocol WebSocket endpoint for game clients.
        hass.http.register_view(ButtplugWebSocketView)
        hass.http.register_view(ButtplugLegacyWebSocketView)
        hass.data[DOMAIN]["_server"] = True

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload platforms, stop outputs and drop the connection."""
    await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    data: dict[str, Any] = hass.data.get(DATA_KEY, {}).pop(entry.entry_id, {})
    device: ButtplugDevice | None = data.get("device")
    if device is not None:
        await device.async_shutdown()
    return True
