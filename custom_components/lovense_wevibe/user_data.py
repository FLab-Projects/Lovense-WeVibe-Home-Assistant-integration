"""Per-user favourites and playlists (Pattern Studio).

Kept in ``.storage`` by Home Assistant user id: each person who opens the
studio has their own. Pattern ids that no longer exist are dropped when read.
"""

from __future__ import annotations

from typing import Any
import uuid

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .library import get_library

STORAGE_KEY = f"{DOMAIN}.user_data"
STORAGE_VERSION = 1
SAVE_DELAY = 1
MAX_PLAYLISTS = 50
MAX_PLAYLIST_ITEMS = 300
_DATA_KEY = f"{DOMAIN}_user_data"


class UserData:
    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._data: dict[str, Any] | None = None

    async def _load(self) -> dict[str, Any]:
        if self._data is None:
            self._data = (await self._store.async_load()) or {"users": {}}
        return self._data

    async def _user(self, user_id: str) -> dict[str, Any]:
        data = await self._load()
        return data["users"].setdefault(user_id, {"favorites": [], "playlists": []})

    def _save(self) -> None:
        self._store.async_delay_save(lambda: self._data or {"users": {}}, SAVE_DELAY)

    async def async_get(self, user_id: str) -> dict[str, Any]:
        """The user's favourites and playlists, without deleted patterns."""
        user = await self._user(user_id)
        library = get_library(self.hass)

        def exists(item_id: str) -> bool:
            return library.get(item_id) is not None

        return {
            "favorites": [i for i in user["favorites"] if exists(i)],
            "playlists": [
                {**playlist, "items": [i for i in playlist["items"] if exists(i)]}
                for playlist in user["playlists"]
            ],
        }

    async def async_set_favorite(self, user_id: str, item_id: str, favorite: bool) -> None:
        user = await self._user(user_id)
        if item_id in user["favorites"]:
            user["favorites"].remove(item_id)
        if favorite:
            user["favorites"].insert(0, item_id)  # newest first
        self._save()

    async def async_save_playlist(
        self, user_id: str, playlist_id: str | None, name: str, items: list[str]
    ) -> str:
        user = await self._user(user_id)
        items = list(dict.fromkeys(items))[:MAX_PLAYLIST_ITEMS]
        for playlist in user["playlists"]:
            if playlist["id"] == playlist_id:
                playlist["name"] = name
                playlist["items"] = items
                break
        else:
            if len(user["playlists"]) >= MAX_PLAYLISTS:
                raise ValueError(f"at most {MAX_PLAYLISTS} playlists")
            playlist_id = uuid.uuid4().hex[:10]
            user["playlists"].append({"id": playlist_id, "name": name, "items": items})
        self._save()
        assert playlist_id is not None
        return playlist_id

    async def async_delete_playlist(self, user_id: str, playlist_id: str) -> None:
        user = await self._user(user_id)
        user["playlists"] = [p for p in user["playlists"] if p["id"] != playlist_id]
        self._save()


def get_user_data(hass: HomeAssistant) -> UserData:
    if (data := hass.data.get(_DATA_KEY)) is None:
        data = hass.data[_DATA_KEY] = UserData(hass)
    return data
