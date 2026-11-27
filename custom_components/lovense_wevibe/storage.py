"""Persistent pattern presets (.storage/lovense_wevibe.presets)."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN

STORAGE_KEY = f"{DOMAIN}.presets"
STORAGE_VERSION = 1
SAVE_DELAY = 5

_DATA_KEY: HassKey[PresetStore] = HassKey(f"{DOMAIN}_preset_store")


class PresetStore:
    """Presets of every toy entry: {"presets": {entry_id: [{name, levels}]}}."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._data: dict[str, Any] = {"presets": {}}

    async def async_load(self) -> None:
        data = await self._store.async_load()
        if isinstance(data, dict) and isinstance(data.get("presets"), dict):
            self._data = data

    def presets(self, entry_id: str) -> list[dict[str, Any]]:
        items = self._data["presets"].get(entry_id, [])
        return [
            item
            for item in items
            if isinstance(item, dict)
            and isinstance(item.get("name"), str)
            and isinstance(item.get("levels"), list)
        ]

    @callback
    def async_set(self, entry_id: str, presets: list[dict[str, Any]]) -> None:
        self._data["presets"][entry_id] = [
            {"name": item["name"], "levels": list(item["levels"])} for item in presets
        ]
        self._store.async_delay_save(lambda: self._data, SAVE_DELAY)

    @callback
    def async_remove(self, entry_id: str) -> None:
        if self._data["presets"].pop(entry_id, None) is not None:
            self._store.async_delay_save(lambda: self._data, SAVE_DELAY)


async def async_setup_preset_store(hass: HomeAssistant) -> None:
    """Load the shared store once (component setup)."""
    store = PresetStore(hass)
    await store.async_load()
    hass.data[_DATA_KEY] = store


def get_preset_store(hass: HomeAssistant) -> PresetStore:
    return hass.data[_DATA_KEY]
