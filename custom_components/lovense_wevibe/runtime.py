"""Runtime data attached to config entries."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .const import CONF_ENTRY_TYPE, DOMAIN, ENTRY_TYPE_TOY
from .pattern_player import PatternPlayer
from .toy import Toy


@dataclass(slots=True)
class ToyRuntime:
    """Everything a toy entry's platforms need."""

    toy: Toy
    player: PatternPlayer


type ToyConfigEntry = ConfigEntry[ToyRuntime]


def runtime_for_device(hass: HomeAssistant, device_id: str) -> ToyRuntime | None:
    """The loaded toy behind a device id."""
    device = dr.async_get(hass).async_get(device_id)
    if device is None:
        return None
    # a device belongs to one config entry (config_entries is deprecated)
    own = getattr(device, "config_entry_id", None)
    for entry_id in [own] if own else device.config_entries:
        entry = hass.config_entries.async_get_entry(entry_id)
        if (
            entry is not None
            and entry.domain == DOMAIN
            and entry.data.get(CONF_ENTRY_TYPE) == ENTRY_TYPE_TOY
            and entry.state is ConfigEntryState.LOADED
        ):
            return entry.runtime_data
    return None


def loaded_toys(hass: HomeAssistant) -> list[ToyRuntime]:
    """Runtime data of every loaded toy entry."""
    return [
        entry.runtime_data
        for entry in hass.config_entries.async_loaded_entries(DOMAIN)
        if entry.data.get(CONF_ENTRY_TYPE) == ENTRY_TYPE_TOY
    ]
