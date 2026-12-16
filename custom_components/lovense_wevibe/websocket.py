"""WebSocket commands for the pattern library (used by the Pattern Studio).

All commands use Home Assistant authentication and are open to every user,
like the Pattern Studio panel itself (toys can be controlled by any user
through their entities anyway).
"""

from __future__ import annotations

from typing import Any

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import (
    config_validation as cv,
    device_registry as dr,
    entity_registry as er,
)
import voluptuous as vol

from . import pattern_codec
from .const import (
    CONF_ENTRY_TYPE,
    DOMAIN,
    ENTRY_TYPE_TOY,
    PROGRAM_MAX_SECONDS,
    PROGRAM_STEP_MS,
)
from .library import LibraryFullError, get_library
from .pattern_model import Pattern, PatternError, to_program, valid_track_name
from .permissions import require_control, require_library
from .protocols import ButtplugProtocolError
from .runtime import ToyRuntime, runtime_for_device
from .services import EXPORT_FORMATS, async_fetch, export
from .studio_lock import get_studio_lock, valid_pin
from .toy import ProgramsFullError, ToyNotConnectedError
from .user_data import get_user_data

MAX_PREVIEW_MINUTES = 0.5


@callback
def async_setup_websocket(hass: HomeAssistant) -> None:
    for command in (
        ws_list,
        ws_get,
        ws_save,
        ws_delete,
        ws_rename,
        ws_import,
        ws_export,
        ws_fetch,
        ws_convert,
        ws_toys,
        ws_preview,
        ws_preview_stop,
        ws_live,
        ws_plan,
        ws_toy,
        ws_lock_status,
        ws_unlock,
        ws_set_pin,
        ws_user_get,
        ws_user_favorite,
        ws_user_playlist_save,
        ws_user_playlist_delete,
        ws_play_queue,
        ws_together_level,
        ws_together_play,
        ws_together_stop,
        ws_together_members,
        ws_programs,
        ws_program_upload,
        ws_program_delete,
    ):
        websocket_api.async_register_command(hass, command)


def _track_name(value: str) -> str:
    if not valid_track_name(value):
        raise vol.Invalid(f"unknown track {value!r}")
    return value


def _pattern_error(connection: websocket_api.ActiveConnection, msg_id: int, err: Exception) -> None:
    connection.send_error(msg_id, "invalid_pattern", str(err))


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/patterns/list"})
@callback
def ws_list(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    items = get_library(hass).items()
    connection.send_result(msg["id"], {"patterns": [item.summary() for item in items]})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/patterns/get", vol.Required("pattern_id"): str}
)
@websocket_api.async_response
async def ws_get(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    item = get_library(hass).get(msg["pattern_id"])
    if item is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "no such pattern")
        return
    pattern = await get_library(hass).async_prepare(item)
    connection.send_result(msg["id"], {**item.summary(), "pattern": pattern.to_dict()})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/patterns/save",
        vol.Required("pattern"): dict,
        vol.Optional("pattern_id"): str,
    }
)
@callback
def ws_save(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    require_library(connection.user)
    try:
        pattern = Pattern.from_dict(msg["pattern"])
        item = get_library(hass).async_save(pattern, msg.get("pattern_id"))
    except PatternError as err:
        _pattern_error(connection, msg["id"], err)
        return
    except KeyError:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "pattern is not editable")
        return
    except LibraryFullError:
        connection.send_error(msg["id"], "library_full", "the pattern library is full")
        return
    connection.send_result(msg["id"], item.summary())


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/patterns/rename",
        vol.Required("pattern_id"): str,
        vol.Required("name"): vol.All(str, vol.Length(min=1, max=60)),
    }
)
@callback
def ws_rename(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Rename one of the user's patterns; the answer has the final (unique) name."""
    require_library(connection.user)
    try:
        item = get_library(hass).async_rename(msg["pattern_id"], msg["name"])
    except KeyError:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "pattern is not renamable")
        return
    except ValueError as err:
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT, str(err))
        return
    connection.send_result(msg["id"], item.summary())


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/patterns/delete", vol.Required("pattern_id"): str}
)
@callback
def ws_delete(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    require_library(connection.user)
    try:
        get_library(hass).async_delete(msg["pattern_id"])
    except KeyError:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "pattern is not deletable")
        return
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/patterns/import",
        vol.Required("content"): str,
        vol.Optional("filename"): str,
        vol.Optional("name"): str,
        vol.Optional("funscript_mode"): vol.In(("speed", "position")),
    }
)
@callback
def ws_import(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Convert a file to a pattern without saving it (preview in the studio)."""
    try:
        pattern = pattern_codec.parse(
            msg["content"],
            filename=msg.get("filename"),
            name=msg.get("name"),
            funscript_mode=msg.get("funscript_mode"),
        )
    except PatternError as err:
        _pattern_error(connection, msg["id"], err)
        return
    connection.send_result(msg["id"], _import_result(pattern))


def _import_result(pattern: Pattern) -> dict[str, Any]:
    return {
        "pattern": pattern.to_dict(),
        "duration_ms": pattern.duration_ms,
        "keyframes": pattern.keyframe_count,
    }


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/patterns/export",
        vol.Required("pattern_id"): str,
        vol.Optional("format", default="share_code"): vol.In(EXPORT_FORMATS),
    }
)
@websocket_api.async_response
async def ws_export(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    item = get_library(hass).get(msg["pattern_id"])
    if item is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "no such pattern")
        return
    pattern = await get_library(hass).async_prepare(item)
    connection.send_result(msg["id"], {"content": export(pattern, msg["format"])})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/patterns/fetch",
        vol.Required("url"): cv.url,
        vol.Optional("name"): str,
        vol.Optional("funscript_mode"): vol.In(("speed", "position")),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_fetch(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Download a pattern file and convert it (not saved).

    Admin only: Home Assistant makes the request from its own network.
    """
    try:
        content, filename = await async_fetch(hass, msg["url"])
        pattern = pattern_codec.parse(
            content,
            filename=filename,
            name=msg.get("name"),
            funscript_mode=msg.get("funscript_mode"),
        )
    except PatternError as err:
        _pattern_error(connection, msg["id"], err)
        return
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "download_failed", str(err))
        return
    connection.send_result(msg["id"], _import_result(pattern))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/patterns/convert",
        vol.Required("pattern"): dict,
        vol.Required("format"): vol.In(EXPORT_FORMATS),
    }
)
@callback
def ws_convert(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Export an unsaved pattern (share code, JSON, funscript, Lovense)."""
    try:
        pattern = Pattern.from_dict(msg["pattern"])
    except PatternError as err:
        _pattern_error(connection, msg["id"], err)
        return
    connection.send_result(msg["id"], {"content": export(pattern, msg["format"])})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/toys"})
@callback
def ws_toys(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Configured toys for the studio's toy picker."""
    registry = dr.async_get(hass)
    toys = []
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        if entry.data.get(CONF_ENTRY_TYPE) != ENTRY_TYPE_TOY:
            continue
        runtime: ToyRuntime = entry.runtime_data
        toy = runtime.toy
        device = registry.async_get_device_by_identifier((DOMAIN, toy.address), entry.entry_id)
        if device is None or not runtime.player.supported:
            continue
        toys.append(
            {
                "device_id": device.id,
                "name": device.name_by_user or device.name or toy.model_name,
                "connected": toy.connected,
                "tracks": sorted({output[0] for output in runtime.player.pattern_outputs()}),
                # how the toy quantises: steps per output kind after the max
                # level, the start level, volume and pattern intensity
                "levels": {
                    kind: max(abs(low), abs(high))
                    for kind, _index, low, high in runtime.player.pattern_outputs()
                },
                "start_level": toy.start_level,
                # keeps programs that its own button plays (see programs/*)
                "programs": toy.programs_supported,
                "power_scale": toy.power_scale,
                "intensity": runtime.player.intensity,
            }
        )
    connection.send_result(msg["id"], {"toys": toys})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/patterns/preview",
        vol.Required("device_id"): str,
        vol.Required("pattern"): dict,
        vol.Optional("position_ms", default=0): vol.All(vol.Coerce(float), vol.Range(min=0)),
    }
)
@callback
def ws_preview(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Play an unsaved pattern on a toy.

    Sending it again (after an edit) continues from ``position_ms``; playback
    stops 30 seconds after the last call.
    """
    require_control(hass, connection.user, [msg["device_id"]])
    runtime = runtime_for_device(hass, msg["device_id"])
    if runtime is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "no such toy")
        return
    try:
        pattern = Pattern.from_dict(msg["pattern"])
        runtime.player.async_play(pattern, minutes=MAX_PREVIEW_MINUTES, start_ms=msg["position_ms"])
    except PatternError as err:
        _pattern_error(connection, msg["id"], err)
        return
    except ToyNotConnectedError:
        connection.send_error(msg["id"], "not_connected", "the toy is not connected")
        return
    connection.send_result(
        msg["id"],
        {
            "tempo": runtime.player.tempo,
            "intensity": runtime.player.intensity,
            "duration_ms": pattern.duration_ms,
            "position_ms": runtime.player.position_ms,
        },
    )


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/patterns/preview_stop", vol.Required("device_id"): str}
)
@websocket_api.async_response
async def ws_preview_stop(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    runtime = runtime_for_device(hass, msg["device_id"])
    if runtime is not None:
        await runtime.player.async_stop()
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/patterns/live",
        vol.Required("device_id"): str,
        vol.Required("values"): {
            vol.All(str, _track_name): vol.All(vol.Coerce(float), vol.Range(min=-1, max=1))
        },
    }
)
@callback
def ws_live(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Drive a toy live while recording; it stops by itself 2 s after the last call."""
    require_control(hass, connection.user, [msg["device_id"]])
    runtime = runtime_for_device(hass, msg["device_id"])
    if runtime is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "no such toy")
        return
    try:
        runtime.player.async_live(msg["values"])
    except ToyNotConnectedError:
        connection.send_error(msg["id"], "not_connected", "the toy is not connected")
        return
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/patterns/plan",
        vol.Required("device_id"): str,
        vol.Required("tracks"): [vol.All(str, _track_name)],
    }
)
@callback
def ws_plan(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """How a pattern with these tracks plays on a toy (see channels.py)."""
    runtime = runtime_for_device(hass, msg["device_id"])
    if runtime is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "no such toy")
        return
    connection.send_result(msg["id"], runtime.player.channel_plan(msg["tracks"]).as_dict())


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/toy", vol.Required("device_id"): str}
)
@callback
def ws_toy(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """A toy's entities by role, for the studio's control screen.

    The panel reads their states from ``hass.states`` and changes them with
    the usual entity actions, so it stays in step with every dashboard.
    """
    runtime = runtime_for_device(hass, msg["device_id"])
    if runtime is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "no such toy")
        return
    prefix = f"{runtime.toy.address}_"
    entities = {
        entry.unique_id.removeprefix(prefix): entry.entity_id
        for entry in er.async_entries_for_device(er.async_get(hass), msg["device_id"])
        if entry.platform == DOMAIN and entry.unique_id.startswith(prefix)
    }
    outputs = [
        {
            "kind": kind,
            "index": index,
            "range": [low, high],
            "level": entities.get(f"{kind}_{index}"),
            "enabled": entities.get(f"pattern_{kind}"),
            "power": entities.get(f"pattern_power_{kind}"),
        }
        for kind, index, low, high in runtime.player.pattern_outputs()
    ]
    connection.send_result(msg["id"], {"entities": entities, "outputs": outputs})


# -- PIN lock of the panel (studio_lock.py) ----------------------------------------------


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/studio/lock"})
@websocket_api.async_response
async def ws_lock_status(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Whether the studio has a PIN, and after how long it locks itself."""
    connection.send_result(msg["id"], await get_studio_lock(hass).async_status())


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/studio/unlock", vol.Required("pin"): str}
)
@websocket_api.async_response
async def ws_unlock(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Check a PIN; after a few misses the answer is to wait."""
    ok, wait = await get_studio_lock(hass).async_check(msg["pin"])
    connection.send_result(msg["id"], {"ok": ok, "wait": round(wait)})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/studio/set_pin",
        # a string sets the PIN, None removes it, no key keeps it (minutes only)
        vol.Optional("pin"): vol.Any(None, str),
        vol.Optional("lock_minutes", default=5): vol.All(int, vol.Range(min=1, max=240)),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_set_pin(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Set or remove the studio's PIN (admin only)."""
    lock = get_studio_lock(hass)
    if "pin" not in msg:
        await lock.async_set_minutes(msg["lock_minutes"])
        connection.send_result(msg["id"], await lock.async_status())
        return
    pin = msg["pin"]
    if pin is not None and not valid_pin(pin):
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT, "4 to 8 digits")
        return
    await lock.async_set(pin, msg["lock_minutes"])
    connection.send_result(msg["id"], await get_studio_lock(hass).async_status())


# -- favourites and playlists, per Home Assistant user (user_data.py) ---------------------


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/user/get"})
@websocket_api.async_response
async def ws_user_get(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """The current user's favourites and playlists."""
    connection.send_result(msg["id"], await get_user_data(hass).async_get(connection.user.id))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/user/favorite",
        vol.Required("pattern_id"): str,
        vol.Required("favorite"): bool,
    }
)
@websocket_api.async_response
async def ws_user_favorite(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Add a pattern to the user's favourites or take it away."""
    if get_library(hass).get(msg["pattern_id"]) is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "no such pattern")
        return
    data = get_user_data(hass)
    await data.async_set_favorite(connection.user.id, msg["pattern_id"], msg["favorite"])
    connection.send_result(msg["id"], await data.async_get(connection.user.id))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/user/playlist_save",
        vol.Optional("playlist_id"): str,
        vol.Required("name"): vol.All(str, vol.Length(min=1, max=60)),
        vol.Required("items"): [str],
    }
)
@websocket_api.async_response
async def ws_user_playlist_save(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Create a playlist (no id) or replace one's name and items."""
    data = get_user_data(hass)
    try:
        playlist_id = await data.async_save_playlist(
            connection.user.id, msg.get("playlist_id"), msg["name"].strip(), msg["items"]
        )
    except ValueError as err:
        connection.send_error(msg["id"], "too_many", str(err))
        return
    result = await data.async_get(connection.user.id)
    connection.send_result(msg["id"], {**result, "playlist_id": playlist_id})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/user/playlist_delete", vol.Required("playlist_id"): str}
)
@websocket_api.async_response
async def ws_user_playlist_delete(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    data = get_user_data(hass)
    await data.async_delete_playlist(connection.user.id, msg["playlist_id"])
    connection.send_result(msg["id"], await data.async_get(connection.user.id))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/patterns/play_queue",
        vol.Required("device_id"): str,
        vol.Required("ids"): [str],
        vol.Optional("start_id"): str,
        vol.Optional("name"): str,
    }
)
@callback
def ws_play_queue(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Play a playlist (or the favourites): next/previous go through it."""
    require_control(hass, connection.user, [msg["device_id"]])
    runtime = runtime_for_device(hass, msg["device_id"])
    if runtime is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "no such toy")
        return
    try:
        runtime.player.view.async_play_queue(msg["ids"], msg.get("start_id"), msg.get("name"))
    except ToyNotConnectedError:
        connection.send_error(msg["id"], "not_connected", "the toy is not connected")
        return
    connection.send_result(msg["id"])


# -- together: every chosen toy at once, each through its own settings --------------------


def _together(hass: HomeAssistant, device_ids: list[str]) -> list[tuple[str, ToyRuntime]]:
    """The chosen toys that are connected now, in the order given."""
    found = [(device_id, runtime_for_device(hass, device_id)) for device_id in device_ids]
    return [(i, runtime) for i, runtime in found if runtime is not None and runtime.toy.connected]


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/together/level",
        vol.Required("device_ids"): [str],
        vol.Required("share"): vol.All(vol.Coerce(float), vol.Range(min=0, max=1)),
    }
)
@callback
def ws_together_level(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """One level for every output of every chosen toy (the shared orb).

    Each toy turns it into its own strength through its overall power and
    start level, so one share feels right to each person. Rotation keeps its
    direction.
    """
    require_control(hass, connection.user, msg["device_ids"])
    runtimes = [runtime for _id, runtime in _together(hass, msg["device_ids"])]
    for runtime in runtimes:
        toy, player = runtime.toy, runtime.player
        player.async_unjoin()  # a shared pattern no longer drives it
        player.async_stop_patterns()
        for output in toy.level_outputs:
            kind, index = output["type"], int(output["index"])
            low, high = toy.user_range(kind, index)
            sign = -1 if low < 0 and toy.requested_level(kind, index) < 0 else 1
            toy.async_set_level(kind, index, sign * round(high * msg["share"]))
    connection.send_result(msg["id"], {"toys": len(runtimes)})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/together/play",
        vol.Required("device_ids"): [str],
        vol.Required("ids"): [str],
        vol.Optional("start_id"): str,
        vol.Optional("name"): str,
    }
)
@callback
def ws_together_play(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Play patterns on every chosen toy: the first leads, the others follow.

    A group (media_player.join) under the hood: every member plays the same
    moment through its own channels, pattern strength, power and start level.
    """
    require_control(hass, connection.user, msg["device_ids"])
    chosen = _together(hass, msg["device_ids"])
    if not chosen:
        connection.send_error(msg["id"], "not_connected", "none of the toys is connected")
        return
    if not any(get_library(hass).get(i) is not None for i in msg["ids"]):
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "no such pattern")
        return
    (leader_id, leader), *rest = chosen
    others = [runtime for _id, runtime in rest]
    leader.player.async_unjoin()
    for runtime in others:
        runtime.player.async_stop_patterns()
    leader.player.async_join([runtime.player for runtime in others])
    if len(msg["ids"]) == 1:
        leader.player.queue = leader.player.queue_name = None
        leader.player.async_play(get_library(hass).get(msg["ids"][0]))
    else:
        leader.player.async_play_queue(msg["ids"], msg.get("start_id"), msg.get("name"))
    connection.send_result(msg["id"], {"leader": leader_id})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/together/stop", vol.Required("device_ids"): [str]}
)
@websocket_api.async_response
async def ws_together_stop(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Stop the chosen toys and break up their group."""
    for _id, runtime in _together(hass, msg["device_ids"]):
        runtime.player.async_unjoin()
        await runtime.player.async_stop()
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/together/members",
        vol.Required("device_ids"): [str],
        vol.Optional("removed", default=[]): [str],
    }
)
@websocket_api.async_response
async def ws_together_members(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """A toy was ticked in or out while playing together: regroup on the fly.

    A removed toy leaves the shared pattern and switches off; an added one
    joins it at the same moment. If the leader itself is removed, the next
    chosen toy takes over the pattern where it was.
    """
    require_control(hass, connection.user, msg["device_ids"])
    chosen = [runtime.player for _id, runtime in _together(hass, msg["device_ids"])]
    removed = [runtime.player for _id, runtime in _together(hass, msg["removed"])]
    # the shared pattern, if one is playing: a leader with members, or a lone player
    leader = next(
        (p for p in [*chosen, *removed] if p.leader is None and (p.members or p.playing)),
        None,
    )
    if leader is not None and leader in removed:
        successor = next((p for p in chosen if p is not leader), None)
        item, pattern, position = leader.item, leader.pattern, leader.position_ms
        queue, queue_name = leader.queue, leader.queue_name
        playing = leader.playing and pattern is not None and leader.music is None
        followers = [p for p in leader.members if p in chosen and p is not successor]
        leader.async_unjoin()
        await leader.async_stop()
        if successor is not None and playing:
            successor.async_unjoin()
            successor.async_join(followers)
            successor.queue, successor.queue_name = queue, queue_name
            successor.async_play(item or pattern, start_ms=position)
        leader = successor if playing else None
    else:
        for player in removed:
            if player.leader is not None:
                player.async_unjoin()  # leaves the group and switches off
            await player.async_stop()
    if leader is not None and leader.playing:
        newcomers = [p for p in chosen if p is not leader and p.leader is not leader]
        if newcomers:
            leader.async_join(newcomers)
    connection.send_result(msg["id"])


# -- programs stored on the toy ------------------------------------------------------


def _toy_error(connection: websocket_api.ActiveConnection, msg_id: int, err: Exception) -> None:
    if isinstance(err, ToyNotConnectedError):
        connection.send_error(msg_id, "not_connected", "the toy is not connected")
    elif isinstance(err, ProgramsFullError):
        connection.send_error(msg_id, "programs_full", "every program slot on the toy is taken")
    else:
        connection.send_error(msg_id, "toy_error", str(err))


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/programs/list", vol.Required("device_id"): str}
)
@websocket_api.async_response
async def ws_programs(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """The programs on a toy, each as digits 0-9, one per ``step_ms``."""
    runtime = runtime_for_device(hass, msg["device_id"])
    if runtime is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "no such toy")
        return
    try:
        programs = await runtime.toy.async_programs()
    except (ToyNotConnectedError, ButtplugProtocolError) as err:
        _toy_error(connection, msg["id"], err)
        return
    store = runtime.toy.protocol.programs()
    connection.send_result(
        msg["id"],
        {
            "programs": programs,
            "slots": store.slots if store else 0,
            "step_ms": PROGRAM_STEP_MS,
            "max_seconds": PROGRAM_MAX_SECONDS,
        },
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/programs/upload",
        vol.Required("device_id"): str,
        vol.Exclusive("pattern_id", "source"): str,
        vol.Exclusive("pattern", "source"): dict,
    }
)
@websocket_api.async_response
async def ws_program_upload(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Write a pattern to the toy as a program (a subscription).

    Answers at once, then sends ``{"done", "total"}`` events while the pieces
    go out and a last ``{"slot"}`` (or ``{"error"}``) event. The upload takes
    about as long as the program plays.
    """
    require_control(hass, connection.user, [msg["device_id"]])
    runtime = runtime_for_device(hass, msg["device_id"])
    if runtime is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "no such toy")
        return
    try:
        if "pattern_id" in msg:
            library = get_library(hass)
            item = library.get(msg["pattern_id"])
            if item is None:
                connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "no such pattern")
                return
            pattern = await library.async_prepare(item)
        else:
            pattern = Pattern.from_dict(msg.get("pattern") or {})
    except PatternError as err:
        _pattern_error(connection, msg["id"], err)
        return
    digits = to_program(pattern, PROGRAM_STEP_MS, PROGRAM_MAX_SECONDS * 1000)
    msg_id = msg["id"]
    connection.send_result(msg_id, {"digits": digits})

    def progress(done: int, total: int) -> None:
        connection.send_message(websocket_api.event_message(msg_id, {"done": done, "total": total}))

    async def upload() -> None:
        try:
            slot = await runtime.toy.async_program_upload(digits, progress)
        except (ToyNotConnectedError, ProgramsFullError, ButtplugProtocolError) as err:
            code = (
                "not_connected"
                if isinstance(err, ToyNotConnectedError)
                else "programs_full"
                if isinstance(err, ProgramsFullError)
                else "toy_error"
            )
            connection.send_message(websocket_api.event_message(msg_id, {"error": code}))
            return
        connection.send_message(websocket_api.event_message(msg_id, {"slot": slot}))

    # leaving the page does not cut a program in half on the toy: the upload
    # finishes, it only stops reporting
    connection.subscriptions[msg_id] = lambda: None
    hass.async_create_task(upload(), f"{DOMAIN} program upload")


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/programs/delete",
        vol.Required("device_id"): str,
        vol.Required("index"): vol.All(int, vol.Range(min=0, max=9)),
    }
)
@websocket_api.async_response
async def ws_program_delete(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    require_control(hass, connection.user, [msg["device_id"]])
    runtime = runtime_for_device(hass, msg["device_id"])
    if runtime is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "no such toy")
        return
    try:
        await runtime.toy.async_program_remove(msg["index"])
    except (ToyNotConnectedError, ButtplugProtocolError) as err:
        _toy_error(connection, msg["id"], err)
        return
    connection.send_result(msg["id"], {"programs": runtime.toy.programs or []})
