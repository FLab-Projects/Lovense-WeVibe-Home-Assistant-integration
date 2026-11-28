"""PIN lock of the Pattern Studio panel (a curtain for a shared tablet).

The PIN is kept as a salted PBKDF2 hash in ``.storage``. It is not access
control: the toys' entities stay reachable to any Home Assistant user. Wrong
PINs are slowed down: after a few misses the lock refuses tries for a while.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN

STORAGE_KEY = f"{DOMAIN}.studio_lock"
STORAGE_VERSION = 1
ITERATIONS = 120_000
DEFAULT_LOCK_MINUTES = 5
#: misses allowed before the lock starts refusing tries
FREE_TRIES = 5
#: refusal after each further miss, seconds (doubles, capped)
BASE_DELAY = 30
MAX_DELAY = 15 * 60
_DATA_KEY = f"{DOMAIN}_studio_lock"


def valid_pin(pin: str) -> bool:
    return pin.isdigit() and 4 <= len(pin) <= 8


def _hash(pin: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, ITERATIONS).hex()


class StudioLock:
    """The studio's PIN, loaded lazily from storage."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._data: dict[str, Any] | None = None
        self._misses = 0
        self._blocked_until = 0.0

    async def _load(self) -> dict[str, Any]:
        if self._data is None:
            self._data = await self._store.async_load() or {}
        return self._data

    async def async_status(self) -> dict[str, Any]:
        data = await self._load()
        return {
            "enabled": bool(data.get("hash")),
            "lock_minutes": data.get("lock_minutes", DEFAULT_LOCK_MINUTES),
            # like a phone's lock screen: the keypad unlocks on the last digit
            "length": data.get("length", 0) if data.get("hash") else 0,
        }

    async def async_set(self, pin: str | None, lock_minutes: int) -> None:
        """Set (or with ``None`` remove) the PIN."""
        data = await self._load()
        if pin is None:
            data.pop("hash", None)
            data.pop("salt", None)
            data.pop("length", None)
        else:
            salt = secrets.token_bytes(16)
            data["salt"] = salt.hex()
            data["hash"] = await self.hass.async_add_executor_job(_hash, pin, salt)
            data["length"] = len(pin)
        data["lock_minutes"] = lock_minutes
        self._misses = 0
        self._blocked_until = 0.0
        await self._store.async_save(data)

    async def async_set_minutes(self, lock_minutes: int) -> None:
        data = await self._load()
        data["lock_minutes"] = lock_minutes
        await self._store.async_save(data)

    async def async_check(self, pin: str) -> tuple[bool, float]:
        """(PIN right, seconds to wait before the next try)."""
        data = await self._load()
        if not data.get("hash"):
            return True, 0.0
        now = time.monotonic()
        if now < self._blocked_until:
            return False, self._blocked_until - now
        expected = data["hash"]
        actual = await self.hass.async_add_executor_job(_hash, pin, bytes.fromhex(data["salt"]))
        if hmac.compare_digest(expected, actual):
            self._misses = 0
            return True, 0.0
        self._misses += 1
        wait = 0.0
        if self._misses >= FREE_TRIES:
            wait = min(MAX_DELAY, BASE_DELAY * 2 ** (self._misses - FREE_TRIES))
            self._blocked_until = now + wait
        return False, wait


def get_studio_lock(hass: HomeAssistant) -> StudioLock:
    if (lock := hass.data.get(_DATA_KEY)) is None:
        lock = hass.data[_DATA_KEY] = StudioLock(hass)
    return lock
