"""Persistent storage for the integration (saved pattern presets)."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

_LOGGER = logging.getLogger(__name__)

STORAGE_KEY = "lovense_wevibe"

#: pre-rename storage file (.storage/buttplug); presets are migrated from it
LEGACY_STORAGE_KEY = "buttplug"
STORAGE_VERSION = 1


def _empty_data() -> dict[str, Any]:
    return {"presets": {}}


class ButtplugStore:
    """JSON store wrapper: {entry_id: [presets]}."""

    def __init__(self, store: Store, legacy_store: Store | None = None) -> None:
        self._store = store
        self._legacy_store = legacy_store
        self._lock = asyncio.Lock()

    @classmethod
    async def create(cls, hass: HomeAssistant) -> ButtplugStore:
        store = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        return cls(store, Store(hass, STORAGE_VERSION, LEGACY_STORAGE_KEY))

    async def load_presets(self, entry_id: str) -> list[dict[str, Any]]:
        presets = await self._load_from(self._store, entry_id)
        # one-time migration from the pre-rename storage key: merge into the
        # new store without touching other entries.
        if not presets and self._legacy_store is not None:
            presets = await self._load_from(self._legacy_store, entry_id)
            if presets:
                _LOGGER.info("migrating %d preset(s) from legacy storage", len(presets))
                async with self._lock:
                    new_data = await self._store.async_load()
                    if not isinstance(new_data, dict):
                        new_data = _empty_data()
                    new_data.setdefault("presets", {})[entry_id] = presets
                    await self._store.async_save(new_data)
        return presets

    async def _load_from(self, store: Store, entry_id: str) -> list[dict[str, Any]]:
        data = await store.async_load()
        if not isinstance(data, dict):
            return []
        presets = data.get("presets", {}).get(entry_id, [])
        return [
            {"name": str(item["name"]), "levels": [int(x) for x in item["levels"]]}
            for item in presets
            if isinstance(item, dict)
            and isinstance(item.get("name"), str)
            and isinstance(item.get("levels"), list)
        ]

    async def save_presets(
        self, entry_id: str, presets: list[dict[str, Any]]
    ) -> None:
        serialized = [
            {"name": str(item["name"]), "levels": [int(x) for x in item["levels"]]}
            for item in presets
        ]
        async with self._lock:
            data = await self._store.async_load()
            if not isinstance(data, dict):
                data = _empty_data()
            data.setdefault("presets", {})[entry_id] = serialized
            await self._store.async_save(data)
