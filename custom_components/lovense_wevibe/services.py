"""Actions (services) targeting toys by device."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_DEVICE_ID
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, device_registry as dr
import voluptuous as vol

from .const import CONF_ENTRY_TYPE, DEFAULT_PATTERN_STEP, DOMAIN, ENTRY_TYPE_TOY
from .entity import not_connected_error
from .runtime import ToyRuntime
from .text import parse_sequence
from .toy import ToyNotConnectedError

SERVICE_STOP = "stop"
SERVICE_VIBRATE_FOR = "vibrate_for"
SERVICE_PLAY_SEQUENCE = "play_sequence"

ATTR_LEVEL = "level"
ATTR_MINUTES = "minutes"
ATTR_PATTERN = "pattern"
ATTR_STEP_TIME = "step_time"

_DEVICES = {vol.Required(ATTR_DEVICE_ID): vol.All(cv.ensure_list, [cv.string])}

STOP_SCHEMA = vol.Schema(_DEVICES)
VIBRATE_FOR_SCHEMA = vol.Schema(
    {
        **_DEVICES,
        vol.Required(ATTR_LEVEL): vol.All(vol.Coerce(int), vol.Range(min=0, max=20)),
        vol.Required(ATTR_MINUTES): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=720)),
    }
)
PLAY_SEQUENCE_SCHEMA = vol.Schema(
    {
        **_DEVICES,
        vol.Required(ATTR_PATTERN): cv.string,
        vol.Optional(ATTR_STEP_TIME, default=DEFAULT_PATTERN_STEP): vol.All(
            vol.Coerce(float), vol.Range(min=0.1, max=30)
        ),
    }
)


def _runtimes(hass: HomeAssistant, call: ServiceCall) -> list[ToyRuntime]:
    """Loaded toys for the call's device ids."""
    registry = dr.async_get(hass)
    runtimes: list[ToyRuntime] = []
    for device_id in call.data[ATTR_DEVICE_ID]:
        device = registry.async_get(device_id)
        runtime = None
        if device is not None:
            for entry_id in device.config_entries:
                entry = hass.config_entries.async_get_entry(entry_id)
                if (
                    entry is not None
                    and entry.domain == DOMAIN
                    and entry.data.get(CONF_ENTRY_TYPE) == ENTRY_TYPE_TOY
                    and entry.state is ConfigEntryState.LOADED
                ):
                    runtime = entry.runtime_data
        if runtime is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="device_not_found",
                translation_placeholders={"device_id": device_id},
            )
        runtimes.append(runtime)
    return runtimes


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the integration's actions (once, in async_setup)."""

    async def _stop(call: ServiceCall) -> None:
        for runtime in _runtimes(hass, call):
            await runtime.player.async_stop()

    async def _vibrate_for(call: ServiceCall) -> None:
        for runtime in _runtimes(hass, call):
            try:
                await runtime.player.async_vibrate_for(
                    call.data[ATTR_LEVEL], call.data[ATTR_MINUTES]
                )
            except ToyNotConnectedError as err:
                raise not_connected_error(err) from err

    async def _play_sequence(call: ServiceCall) -> None:
        try:
            levels = parse_sequence(call.data[ATTR_PATTERN])
        except ValueError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_pattern",
                translation_placeholders={"pattern": call.data[ATTR_PATTERN]},
            ) from err
        for runtime in _runtimes(hass, call):
            try:
                runtime.player.async_play_sequence(levels, call.data[ATTR_STEP_TIME])
            except ToyNotConnectedError as err:
                raise not_connected_error(err) from err

    hass.services.async_register(DOMAIN, SERVICE_STOP, _stop, schema=STOP_SCHEMA)
    hass.services.async_register(
        DOMAIN, SERVICE_VIBRATE_FOR, _vibrate_for, schema=VIBRATE_FOR_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_PLAY_SEQUENCE, _play_sequence, schema=PLAY_SEQUENCE_SCHEMA
    )
