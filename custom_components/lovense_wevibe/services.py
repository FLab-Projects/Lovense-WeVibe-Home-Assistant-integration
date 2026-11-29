"""Actions: control toys and manage the pattern library."""

from __future__ import annotations

import json
import logging
from typing import Any

import aiohttp
from homeassistant.auth.models import User
from homeassistant.const import ATTR_DEVICE_ID
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import (
    HomeAssistantError,
    ServiceValidationError,
    Unauthorized,
    UnknownUser,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import voluptuous as vol

from . import pattern_codec
from .const import CONF_ENTRY_TYPE, DOMAIN, ENTRY_TYPE_SERVER
from .entity import not_connected_error
from .library import MAX_USER_PATTERNS, LibraryFullError, LibraryItem, get_library
from .pattern_model import Pattern, PatternError
from .permissions import require_control, require_library
from .runtime import ToyRuntime, loaded_toys, runtime_for_device
from .toy import ToyNotConnectedError

_LOGGER = logging.getLogger(__name__)

SERVICE_STOP = "stop"
SERVICE_VIBRATE_FOR = "vibrate_for"
SERVICE_PLAY_PATTERN = "play_pattern"
SERVICE_IMPORT_PATTERN = "import_pattern"
SERVICE_EXPORT_PATTERN = "export_pattern"
SERVICE_DELETE_PATTERN = "delete_pattern"
SERVICE_STOP_ALL = "stop_all"
SERVICE_FOLLOW = "follow"
SERVICE_SLEEP_TIMER = "sleep_timer"
SERVICE_PROBE_MOTION = "probe_motion"

ATTR_LEVEL = "level"
ATTR_MINUTES = "minutes"
ATTR_PATTERN = "pattern"
ATTR_INTENSITY = "intensity"
ATTR_TEMPO = "tempo"
ATTR_LOOP = "loop"
ATTR_URL = "url"
ATTR_CONTENT = "content"
ATTR_NAME = "name"
ATTR_FILENAME = "filename"
ATTR_FUNSCRIPT_MODE = "funscript_mode"
ATTR_FORMAT = "format"
ATTR_ENTITY_ID = "entity_id"
ATTR_ATTRIBUTE = "attribute"
ATTR_MIN = "min"
ATTR_MAX = "max"
ATTR_OUTPUT = "output"
ATTR_FADE_IN = "fade_in"

FETCH_TIMEOUT = 15
EXPORT_FORMATS = ("share_code", "json", "funscript", "lovense")

_DEVICES = {vol.Required(ATTR_DEVICE_ID): vol.All(cv.ensure_list, [cv.string])}

STOP_SCHEMA = vol.Schema(_DEVICES)
VIBRATE_FOR_SCHEMA = vol.Schema(
    {
        **_DEVICES,
        vol.Required(ATTR_LEVEL): vol.All(vol.Coerce(int), vol.Range(min=0, max=20)),
        vol.Required(ATTR_MINUTES): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=720)),
    }
)
PLAY_PATTERN_SCHEMA = vol.Schema(
    {
        **_DEVICES,
        vol.Required(ATTR_PATTERN): cv.string,
        vol.Optional(ATTR_INTENSITY): vol.All(vol.Coerce(float), vol.Range(min=5, max=100)),
        vol.Optional(ATTR_TEMPO): vol.All(vol.Coerce(float), vol.Range(min=25, max=400)),
        vol.Optional(ATTR_MINUTES): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=720)),
        vol.Optional(ATTR_LOOP): cv.boolean,
        vol.Optional(ATTR_FADE_IN): vol.All(vol.Coerce(float), vol.Range(min=0, max=120)),
    }
)
IMPORT_PATTERN_SCHEMA = vol.Schema(
    vol.All(
        {
            vol.Exclusive(ATTR_URL, "source"): cv.url,
            vol.Exclusive(ATTR_CONTENT, "source"): cv.string,
            vol.Optional(ATTR_NAME): vol.All(cv.string, vol.Length(min=1, max=60)),
            vol.Optional(ATTR_FILENAME): cv.string,
            vol.Optional(ATTR_FUNSCRIPT_MODE): vol.In(("speed", "position")),
        },
        cv.has_at_least_one_key(ATTR_URL, ATTR_CONTENT),
    )
)
EXPORT_PATTERN_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_PATTERN): cv.string,
        vol.Optional(ATTR_FORMAT, default="share_code"): vol.In(EXPORT_FORMATS),
    }
)
DELETE_PATTERN_SCHEMA = vol.Schema({vol.Required(ATTR_PATTERN): cv.string})
STOP_ALL_SCHEMA = vol.Schema({})
PROBE_MOTION_SCHEMA = vol.Schema(
    {
        **_DEVICES,
        vol.Optional("seconds", default=10): vol.All(vol.Coerce(float), vol.Range(min=2, max=30)),
    }
)
SLEEP_TIMER_SCHEMA = vol.Schema(
    {
        **_DEVICES,
        vol.Required(ATTR_MINUTES): vol.All(vol.Coerce(float), vol.Range(min=0, max=720)),
    }
)
FOLLOW_SCHEMA = vol.Schema(
    {
        **_DEVICES,
        vol.Required(ATTR_ENTITY_ID): cv.entity_id,
        vol.Optional(ATTR_ATTRIBUTE): cv.string,
        vol.Optional(ATTR_MIN): vol.Coerce(float),
        vol.Optional(ATTR_MAX): vol.Coerce(float),
        vol.Optional(ATTR_OUTPUT, default="vibrate"): vol.In(
            ("vibrate", "rotate", "constrict", "oscillate")
        ),
        vol.Optional(ATTR_MINUTES): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=720)),
    }
)


def _error(key: str, **placeholders: str) -> ServiceValidationError:
    return ServiceValidationError(
        translation_domain=DOMAIN, translation_key=key, translation_placeholders=placeholders
    )


async def _user(hass: HomeAssistant, call: ServiceCall) -> User | None:
    """Who called (None: an automation, a script or the system)."""
    if not call.context.user_id:
        return None
    if (user := await hass.auth.async_get_user(call.context.user_id)) is None:
        raise UnknownUser(context=call.context, user_id=call.context.user_id)
    return user


async def _controlled(hass: HomeAssistant, call: ServiceCall) -> list[ToyRuntime]:
    """The call's toys, once its user may drive every one of them."""
    require_control(hass, await _user(hass, call), call.data[ATTR_DEVICE_ID])
    return _runtimes(hass, call)


def _runtimes(hass: HomeAssistant, call: ServiceCall) -> list[ToyRuntime]:
    """Loaded toys for the call's device ids."""
    runtimes: list[ToyRuntime] = []
    for device_id in call.data[ATTR_DEVICE_ID]:
        if (runtime := runtime_for_device(hass, device_id)) is None:
            raise _error("device_not_found", device_id=device_id)
        runtimes.append(runtime)
    return runtimes


def resolve_pattern(hass: HomeAssistant, reference: str) -> LibraryItem | Pattern:
    """A library item by id or name, else an inline pattern (code, JSON, "5,10,0")."""
    if (item := get_library(hass).find(reference)) is not None:
        return item
    try:
        return pattern_codec.parse(reference)
    except PatternError as err:
        raise _error("unknown_pattern", pattern=reference[:60]) from err


def export(pattern: Pattern, export_format: str) -> str:
    if export_format == "share_code":
        return pattern_codec.encode_share_code(pattern)
    if export_format == "json":
        return json.dumps(pattern.to_dict(), ensure_ascii=False)
    if export_format == "funscript":
        return json.dumps(pattern_codec.to_funscript(pattern))
    lovense = pattern_codec.to_lovense(pattern)
    return lovense["rule"] + lovense["strength"]


async def async_fetch(hass: HomeAssistant, url: str) -> tuple[str, str]:
    """Download a pattern file; returns (text, file name)."""
    session = async_get_clientsession(hass)
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=FETCH_TIMEOUT)) as response:
            response.raise_for_status()
            declared = response.headers.get("Content-Length", "0")
            if declared.isdigit() and int(declared) > pattern_codec.MAX_INPUT_BYTES:
                raise _error("pattern_too_large")
            data = await response.content.read(pattern_codec.MAX_INPUT_BYTES + 1)
    except (aiohttp.ClientError, TimeoutError) as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="download_failed",
            translation_placeholders={"error": str(err) or type(err).__name__},
        ) from err
    if len(data) > pattern_codec.MAX_INPUT_BYTES:
        raise _error("pattern_too_large")
    return data.decode("utf-8", errors="replace"), url.rsplit("/", 1)[-1].split("?", 1)[0]


def save_imported(hass: HomeAssistant, pattern: Pattern) -> LibraryItem:
    try:
        return get_library(hass).async_save(pattern)
    except LibraryFullError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="library_full",
            translation_placeholders={"limit": str(MAX_USER_PATTERNS)},
        ) from err


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the integration's actions (once, in async_setup)."""

    async def _stop(call: ServiceCall) -> None:
        for runtime in _runtimes(hass, call):
            await runtime.player.async_stop()

    async def _probe_motion(call: ServiceCall) -> ServiceResponse:
        results = {}
        for runtime in await _controlled(hass, call):
            toy = runtime.toy
            if toy.brand != "lovense":
                results[toy.address] = {"model": toy.model_name, "error": "Lovense toys only"}
                continue
            try:
                results[toy.address] = await toy.async_probe_motion(call.data["seconds"])
            except ToyNotConnectedError as err:
                raise not_connected_error(err) from err
        return {"toys": results}

    async def _sleep_timer(call: ServiceCall) -> None:
        for runtime in await _controlled(hass, call):
            runtime.player.async_set_sleep_timer(call.data[ATTR_MINUTES])

    async def _vibrate_for(call: ServiceCall) -> None:
        for runtime in await _controlled(hass, call):
            try:
                await runtime.player.async_vibrate_for(
                    call.data[ATTR_LEVEL], call.data[ATTR_MINUTES]
                )
            except ToyNotConnectedError as err:
                raise not_connected_error(err) from err

    async def _play_pattern(call: ServiceCall) -> None:
        target = resolve_pattern(hass, call.data[ATTR_PATTERN])
        loop = call.data.get(ATTR_LOOP)
        for runtime in await _controlled(hass, call):
            player = runtime.player
            if ATTR_INTENSITY in call.data:
                player.async_set_intensity(call.data[ATTR_INTENSITY])
            if ATTR_TEMPO in call.data:
                player.async_set_tempo(call.data[ATTR_TEMPO])
            try:
                player.async_play(target, minutes=call.data.get(ATTR_MINUTES), once=loop is False)
            except ToyNotConnectedError as err:
                raise not_connected_error(err) from err
            if fade_in := call.data.get(ATTR_FADE_IN):
                # from a whisper up to the intensity (given, or the toy's own)
                player.async_fade_in(player.intensity, fade_in * 60.0)

    async def _import_pattern(call: ServiceCall) -> ServiceResponse:
        user = await _user(hass, call)
        require_library(user)
        filename = call.data.get(ATTR_FILENAME)
        if ATTR_URL in call.data:
            # fetching makes Home Assistant reach any address: administrators only
            if user is not None and not user.is_admin:
                raise Unauthorized(context=call.context, user_id=user.id)
            content, fetched_name = await async_fetch(hass, call.data[ATTR_URL])
            filename = filename or fetched_name
        else:
            content = call.data[ATTR_CONTENT]
        try:
            pattern = pattern_codec.parse(
                content,
                filename=filename,
                name=call.data.get(ATTR_NAME),
                funscript_mode=call.data.get(ATTR_FUNSCRIPT_MODE),
            )
        except PatternError as err:
            raise _error("invalid_pattern_file", error=str(err)) from err
        item = save_imported(hass, pattern)
        return {"id": item.id, **item.summary()}

    async def _export_pattern(call: ServiceCall) -> ServiceResponse:
        target = resolve_pattern(hass, call.data[ATTR_PATTERN])
        if isinstance(target, LibraryItem):
            pattern = await get_library(hass).async_prepare(target)
        else:
            pattern = target
        return {
            "format": call.data[ATTR_FORMAT],
            "content": export(pattern, call.data[ATTR_FORMAT]),
        }

    async def _delete_pattern(call: ServiceCall) -> None:
        require_library(await _user(hass, call))
        library = get_library(hass)
        item = library.find(call.data[ATTR_PATTERN])
        if item is None or not item.editable:
            raise _error("pattern_not_deletable", pattern=call.data[ATTR_PATTERN])
        library.async_delete(item.id)

    async def _stop_all(call: ServiceCall) -> None:
        """Emergency stop: every toy, pattern, music, group and game client."""
        for entry in hass.config_entries.async_loaded_entries(DOMAIN):
            if entry.data.get(CONF_ENTRY_TYPE) == ENTRY_TYPE_SERVER:
                await entry.runtime_data.async_disconnect_clients()
        for runtime in loaded_toys(hass):
            await runtime.player.async_stop()

    async def _follow(call: ServiceCall) -> None:
        for runtime in await _controlled(hass, call):
            try:
                runtime.player.async_follow(
                    call.data[ATTR_ENTITY_ID],
                    attribute=call.data.get(ATTR_ATTRIBUTE),
                    low=call.data.get(ATTR_MIN),
                    high=call.data.get(ATTR_MAX),
                    track=call.data[ATTR_OUTPUT],
                    minutes=call.data.get(ATTR_MINUTES),
                )
            except ToyNotConnectedError as err:
                raise not_connected_error(err) from err
            except ValueError as err:
                raise _error("follow_failed", error=str(err)) from err

    register: Any = hass.services.async_register
    register(DOMAIN, SERVICE_STOP, _stop, schema=STOP_SCHEMA)
    register(DOMAIN, SERVICE_VIBRATE_FOR, _vibrate_for, schema=VIBRATE_FOR_SCHEMA)
    register(DOMAIN, SERVICE_PLAY_PATTERN, _play_pattern, schema=PLAY_PATTERN_SCHEMA)
    register(
        DOMAIN,
        SERVICE_IMPORT_PATTERN,
        _import_pattern,
        schema=IMPORT_PATTERN_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    register(
        DOMAIN,
        SERVICE_EXPORT_PATTERN,
        _export_pattern,
        schema=EXPORT_PATTERN_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    register(DOMAIN, SERVICE_DELETE_PATTERN, _delete_pattern, schema=DELETE_PATTERN_SCHEMA)
    register(DOMAIN, SERVICE_STOP_ALL, _stop_all, schema=STOP_ALL_SCHEMA)
    register(DOMAIN, SERVICE_FOLLOW, _follow, schema=FOLLOW_SCHEMA)
    register(DOMAIN, SERVICE_SLEEP_TIMER, _sleep_timer, schema=SLEEP_TIMER_SCHEMA)
    register(
        DOMAIN,
        SERVICE_PROBE_MOTION,
        _probe_motion,
        schema=PROBE_MOTION_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
