"""Diagnostics (downloadable from the device page)."""

from __future__ import annotations

from typing import Any

from homeassistant.components import bluetooth
from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant

from .const import CONF_ENTRY_TYPE, CONF_TOKEN, ENTRY_TYPE_SERVER
from .library import CATEGORIES
from .runtime import ToyRuntime

TO_REDACT = {CONF_ADDRESS, CONF_TOKEN, "address", "unique_id", "title"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    data: dict[str, Any] = {"entry": async_redact_data(entry.as_dict(), TO_REDACT)}
    if entry.data.get(CONF_ENTRY_TYPE) == ENTRY_TYPE_SERVER:
        server = entry.runtime_data
        data["server"] = {
            "port": server.port,
            "require_token": server.require_token,
            "local_only": server.local_only,
            "clients": server.client_count,
        }
        return data

    runtime: ToyRuntime = entry.runtime_data
    toy = runtime.toy
    service_info = bluetooth.async_last_service_info(hass, toy.address, connectable=True)
    scanner = (
        bluetooth.async_scanner_by_source(hass, service_info.source)
        if service_info is not None
        else None
    )
    data["toy"] = {
        "brand": toy.brand,
        "model_key": toy.model_key,
        "model_name": toy.model_name,
        "variant": toy.protocol.variant,
        "firmware": toy.firmware,
        "connected": toy.connected,
        "connected_via": toy.source
        and getattr(bluetooth.async_scanner_by_source(hass, toy.source), "name", toy.source),
        "last_seen_via": getattr(scanner, "name", None),
        "rssi": service_info.rssi if service_info is not None else None,
        "last_error": toy.last_error,
        "max_level": toy.max_level,
        "power_scale": toy.power_scale,
        "definition": toy.definition,
        "gatt_history": list(toy.history),
        # raw answers to read-only questions; they tell what a new model can do
        "replies": await toy.async_diagnostic_replies(),
    }
    player = runtime.player
    data["patterns"] = {
        "playing": player.playing,
        "pattern": player.title,
        "intensity": player.intensity,
        "tempo": player.tempo,
        "smoothness": player.smoothness,
        "repeat": player.repeat,
        "shuffle": player.shuffle,
        "library": {category: len(player.library.items(category)) for category in CATEGORIES},
    }
    return data
