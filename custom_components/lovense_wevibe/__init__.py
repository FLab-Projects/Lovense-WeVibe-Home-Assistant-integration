"""Lovense & WeVibe toys over Home Assistant Bluetooth (local adapters and proxies)."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, CONF_PORT, EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_ADV_NAME,
    CONF_BRAND,
    CONF_ENTRY_TYPE,
    CONF_LOCAL_ONLY,
    CONF_MAX_LEVEL,
    CONF_MODEL_KEY,
    CONF_PROGRAMS,
    CONF_REQUIRE_TOKEN,
    CONF_TOKEN,
    DEFAULT_MAX_LEVEL,
    DEFAULT_SERVER_PORT,
    DOMAIN,
    ENTRY_TYPE_SERVER,
)
from .library import async_setup_library, get_library
from .panel import async_setup_panel
from .pattern_player import PatternPlayer
from .runtime import ToyConfigEntry, ToyRuntime
from .server import ButtplugServer
from .services import async_setup_services
from .toy import Toy
from .websocket import async_setup_websocket

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.MEDIA_PLAYER,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.TEXT,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    await async_setup_library(hass)
    async_setup_services(hass)
    async_setup_websocket(hass)
    await async_setup_panel(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if entry.data.get(CONF_ENTRY_TYPE) == ENTRY_TYPE_SERVER:
        return await _async_setup_server(hass, entry)
    return await _async_setup_toy(hass, entry)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if entry.data.get(CONF_ENTRY_TYPE) == ENTRY_TYPE_SERVER:
        server: ButtplugServer = entry.runtime_data
        await server.async_stop()
        return True
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    runtime: ToyRuntime = entry.runtime_data
    runtime.player.async_shutdown()
    await runtime.toy.async_stop()
    return True


# -- toys ---------------------------------------------------------------------------


async def _async_setup_toy(hass: HomeAssistant, entry: ToyConfigEntry) -> bool:
    """Set up a toy from its stored model; the toy itself may be switched off."""
    toy = Toy(
        hass,
        address=entry.data[CONF_ADDRESS],
        brand=entry.data[CONF_BRAND],
        model_key=entry.data.get(CONF_MODEL_KEY),
        adv_name=entry.data.get(CONF_ADV_NAME),
        max_level=int(entry.options.get(CONF_MAX_LEVEL, DEFAULT_MAX_LEVEL)),
    )
    player = PatternPlayer(hass, toy, get_library(hass))
    toy.on_identified = _identified_handler(hass, entry, toy)
    toy.programs_supported = bool(entry.data.get(CONF_PROGRAMS))

    @callback
    def _programs(supported: bool) -> None:
        # remembered so the studio knows before the toy connects; no reload needed
        hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_PROGRAMS: supported})

    toy.on_programs = _programs
    entry.runtime_data = ToyRuntime(toy=toy, player=player)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    player.async_start()
    toy.async_start()

    async def _async_on_stop(_event: Event) -> None:
        # stop every output before Home Assistant goes away
        player.async_shutdown()
        await toy.async_stop()

    # a plain listener: unloading after the stop event must not unsubscribe twice
    entry.async_on_unload(hass.bus.async_listen(EVENT_HOMEASSISTANT_STOP, _async_on_stop))
    return True


def _identified_handler(hass: HomeAssistant, entry: ConfigEntry, toy: Toy):
    """Keep the stored model and the device registry in sync with the toy."""

    @callback
    def _identified(model_key: str | None, firmware: int | None) -> None:
        if firmware is not None:
            registry = dr.async_get(hass)
            device = registry.async_get_device_by_identifier((DOMAIN, toy.address), entry.entry_id)
            if device is not None:
                registry.async_update_device(device.id, sw_version=str(firmware))
        if model_key is not None and model_key != entry.data.get(CONF_MODEL_KEY):
            # A different model means different entities: store it and reload.
            _LOGGER.info("%s identified as %s, reloading", toy.address, model_key)
            hass.config_entries.async_update_entry(
                entry, data={**entry.data, CONF_MODEL_KEY: model_key}
            )
            hass.config_entries.async_schedule_reload(entry.entry_id)

    return _identified


# -- Buttplug server --------------------------------------------------------------------


async def _async_setup_server(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    server = ButtplugServer(
        hass,
        port=int(entry.options.get(CONF_PORT, DEFAULT_SERVER_PORT)),
        token=entry.data[CONF_TOKEN],
        require_token=bool(entry.options.get(CONF_REQUIRE_TOKEN, False)),
        local_only=bool(entry.options.get(CONF_LOCAL_ONLY, True)),
    )
    try:
        await server.async_start()
    except OSError as err:
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN,
            translation_key="port_in_use",
            translation_placeholders={"port": str(server.port), "error": str(err)},
        ) from err
    entry.runtime_data = server

    async def _async_on_stop(_event: Event) -> None:
        await server.async_stop()

    # a plain listener: unloading after the stop event must not unsubscribe twice
    entry.async_on_unload(hass.bus.async_listen(EVENT_HOMEASSISTANT_STOP, _async_on_stop))
    return True
