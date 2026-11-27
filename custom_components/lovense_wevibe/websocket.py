"""WebSocket commands for the pattern library (used by the Pattern Studio).

All commands use Home Assistant authentication. Changing the library and
previewing on a toy require an administrator.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
import voluptuous as vol

from . import pattern_codec
from .const import DOMAIN
from .library import LibraryFullError, get_library
from .pattern_model import Pattern, PatternError
from .runtime import runtime_for_device
from .services import EXPORT_FORMATS, export
from .toy import ToyNotConnectedError

MAX_PREVIEW_MINUTES = 0.5


@callback
def async_setup_websocket(hass: HomeAssistant) -> None:
    for command in (
        ws_list,
        ws_get,
        ws_save,
        ws_delete,
        ws_import,
        ws_export,
        ws_preview,
    ):
        websocket_api.async_register_command(hass, command)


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
@callback
def ws_get(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    item = get_library(hass).get(msg["pattern_id"])
    if item is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "no such pattern")
        return
    connection.send_result(msg["id"], {**item.summary(), "pattern": item.pattern.to_dict()})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/patterns/save",
        vol.Required("pattern"): dict,
        vol.Optional("pattern_id"): str,
    }
)
@websocket_api.require_admin
@callback
def ws_save(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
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
    {vol.Required("type"): f"{DOMAIN}/patterns/delete", vol.Required("pattern_id"): str}
)
@websocket_api.require_admin
@callback
def ws_delete(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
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
    connection.send_result(
        msg["id"],
        {
            "pattern": pattern.to_dict(),
            "duration_ms": pattern.duration_ms,
            "keyframes": pattern.keyframe_count,
        },
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/patterns/export",
        vol.Required("pattern_id"): str,
        vol.Optional("format", default="share_code"): vol.In(EXPORT_FORMATS),
    }
)
@callback
def ws_export(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    item = get_library(hass).get(msg["pattern_id"])
    if item is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "no such pattern")
        return
    connection.send_result(msg["id"], {"content": export(item.pattern, msg["format"])})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/patterns/preview",
        vol.Required("device_id"): str,
        vol.Required("pattern"): dict,
    }
)
@websocket_api.require_admin
@callback
def ws_preview(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Play an unsaved pattern on a toy for at most 30 seconds."""
    runtime = runtime_for_device(hass, msg["device_id"])
    if runtime is None:
        connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "no such toy")
        return
    try:
        pattern = Pattern.from_dict(msg["pattern"])
        runtime.player.async_play(pattern, minutes=MAX_PREVIEW_MINUTES)
    except PatternError as err:
        _pattern_error(connection, msg["id"], err)
        return
    except ToyNotConnectedError:
        connection.send_error(msg["id"], "not_connected", "the toy is not connected")
        return
    connection.send_result(msg["id"])
