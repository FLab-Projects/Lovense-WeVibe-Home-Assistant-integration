"""Buttplug v4 WebSocket server: lets Buttplug clients drive HA devices.

Registers a raw WebSocket endpoint (/api/buttplug/ws) speaking the Buttplug
JSON protocol. Game clients (ScriptPlayer, Intiface apps, etc.) connect,
handshake, enumerate HA's connected devices and send OutputCmd messages that
are translated into vendor commands by this integration's device layer.

Security: the endpoint does not require HA auth (Buttplug clients cannot send
HA tokens). Anyone able to reach the HA HTTP port can control connected toys,
so expose it only on trusted networks.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from aiohttp import WSMsgType, web
from bleak import BleakError
from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant

from .const import DATA_KEY
from .device import ButtplugDevice
from .messages import (
    ERROR_DEVICE,
    ERROR_INIT,
    ERROR_MSG,
    PROTOCOL_MAJOR,
    device_entry,
    device_list,
    encode,
    error,
    ok,
    parse,
    parse_output_command,
    server_info,
)
from .protocols import ButtplugProtocolError

_LOGGER = logging.getLogger(__name__)

WS_URL = "/api/lovense_wevibe/ws"
WS_NAME = "api:lovense_wevibe:ws"

#: pre-rename route, kept so older clients keep working
LEGACY_WS_URL = "/api/buttplug/ws"
LEGACY_WS_NAME = "api:buttplug:ws"


class ButtplugWebSocketView(HomeAssistantView):
    """Raw WebSocket endpoint for the Buttplug protocol."""

    url = WS_URL
    name = WS_NAME
    # Buttplug v4 has no authentication layer; a session can only run
    # commands against toys already configured in HA. Restrict access to the
    # HA instance to trusted networks (the same trust boundary applies to
    # the whole HA API).
    requires_auth = False

    async def get(self, request: web.Request) -> web.WebSocketResponse:
        """Handle a WebSocket connection."""
        hass: HomeAssistant = request.app["hass"]
        websocket = web.WebSocketResponse(heartbeat=30)
        await websocket.prepare(request)
        session = ButtplugServerSession(hass, websocket)
        await session.run()
        return websocket


class ButtplugLegacyWebSocketView(ButtplugWebSocketView):
    """Alias of the pre-rename endpoint (/api/buttplug/ws)."""

    url = LEGACY_WS_URL
    name = LEGACY_WS_NAME


class ButtplugServerSession:
    """One client connection: handshake, enumeration and command translation."""

    def __init__(self, hass: HomeAssistant, websocket: web.WebSocketResponse) -> None:
        self._hass = hass
        self._ws = websocket
        self._handshaken = False
        self._client_name = "Unknown"
        self._index_map: dict[int, ButtplugDevice] = {}
        self._listeners: dict[str, Callable[[], None]] = {}
        self._dirty: set[str] = set()

    # -- lifecycle ---------------------------------------------------------

    async def run(self) -> None:
        """Read frames until the client disconnects."""
        _LOGGER.debug("Buttplug server: client connected")
        try:
            async for message in self._ws:
                if message.type == WSMsgType.TEXT:
                    await self._handle_text(message.data)
                elif message.type in (WSMsgType.CLOSED, WSMsgType.ERROR):
                    break
        except (ConnectionResetError, RuntimeError):
            pass
        finally:
            await self._close()

    async def _close(self) -> None:
        """Stop outputs this session touched (fail-safe on client disconnect)."""
        for remove in list(self._listeners.values()):
            remove()
        self._listeners.clear()
        for address in self._dirty:
            for data in self._hass.data.get(DATA_KEY, {}).values():
                device: ButtplugDevice = data.get("device")
                if device is not None and device.address == address and device.connected:
                    try:
                        await device.async_stop_all()
                    except BleakError as err:
                        _LOGGER.debug("stop on close failed: %s", err)
        self._dirty.clear()
        _LOGGER.debug("Buttplug server: client disconnected")

    # -- message handling --------------------------------------------------

    async def _send(self, name: str, body: dict[str, Any]) -> None:
        if self._ws.closed:
            return
        try:
            await self._ws.send_str(encode([(name, body)]))
        except (ConnectionResetError, RuntimeError):
            pass

    async def _send_error(self, message_id: int, code: int, message: str) -> None:
        name, body = error(message_id, code, message)
        await self._send(name, body)

    async def _handle_text(self, data: str) -> None:
        try:
            messages = parse(data)
        except (ValueError, TypeError) as err:
            _LOGGER.debug("Buttplug server: malformed frame: %s", err)
            await self._send_error(0, ERROR_MSG, f"malformed frame: {err}")
            return
        for message_type, body in messages:
            await self._dispatch(message_type, body)

    async def _dispatch(self, message_type: str, body: dict[str, Any]) -> None:
        message_id = int(body.get("Id", 0))

        if message_type == "RequestServerInfo":
            await self._handle_handshake(message_id, body)
            return
        if not self._handshaken:
            await self._send_error(
                message_id, ERROR_INIT, "RequestServerInfo must be sent first"
            )
            return

        if message_type == "Ping":
            await self._send(*ok(message_id))
        elif message_type == "RequestDeviceList":
            entries = self._build_index_map()
            self._register_device_listeners()
            await self._send(*device_list(message_id, entries))
        elif message_type in ("StartScanning", "StopScanning"):
            # Devices are auto-discovered by the integration; scanning is a no-op.
            await self._send(*ok(message_id))
        elif message_type == "OutputCmd":
            await self._handle_output(message_id, body)
        elif message_type == "StopCmd":
            await self._handle_stop(message_id, body)
        elif message_type == "Disconnect":
            await self._send(*ok(message_id))
            await self._ws.close()
        else:
            await self._send_error(message_id, ERROR_MSG, f"unknown message {message_type}")

    async def _handle_handshake(self, message_id: int, body: dict[str, Any]) -> None:
        self._client_name = str(body.get("ClientName", "Unknown"))
        client_major = int(body.get("ProtocolVersionMajor", 0))
        if client_major != PROTOCOL_MAJOR:
            await self._send_error(
                message_id,
                ERROR_INIT,
                f"unsupported spec version {client_major}; "
                f"this server speaks v{PROTOCOL_MAJOR}",
            )
            await self._ws.close()
            return
        self._handshaken = True
        await self._send(*server_info(message_id))
        _LOGGER.debug("Buttplug server: handshake with %s", self._client_name)

    # -- devices -----------------------------------------------------------

    def _connected_devices(self) -> list[ButtplugDevice]:
        return [
            data["device"]
            for data in self._hass.data.get(DATA_KEY, {}).values()
            if data["device"].connected
        ]

    def _build_index_map(self) -> list[dict[str, Any]]:
        devices = sorted(self._connected_devices(), key=lambda d: d.address)
        self._index_map = {index: device for index, device in enumerate(devices)}
        return [
            messages_device_entry(index, device)
            for index, device in self._index_map.items()
        ]

    def _register_device_listeners(self) -> None:
        """Send DeviceList events when device connection state changes."""
        for device in self._connected_devices():
            if device.address not in self._listeners:
                self._listeners[device.address] = device.add_state_listener(
                    self._on_device_state_changed
                )

    def _on_device_state_changed(self) -> None:
        if self._ws.closed:
            return
        entries = self._build_index_map()
        self._register_device_listeners()
        # Event push from a sync callback: schedule the frame on the loop.
        self._hass.loop.create_task(
            self._send(*device_list(0, entries))
        )

    # -- commands ----------------------------------------------------------

    async def _handle_output(self, message_id: int, body: dict[str, Any]) -> None:
        device = self._index_map.get(body.get("DeviceIndex"))
        if device is None:
            await self._send_error(message_id, ERROR_DEVICE, "no device with that index")
            return
        try:
            output_type, value, duration = parse_output_command(
                body.get("Command", {})
            )
        except (KeyError, TypeError, ValueError) as err:
            await self._send_error(message_id, ERROR_MSG, f"malformed command: {err}")
            return
        try:
            if output_type == "hw_position_with_duration":
                await device.async_set_position_duration(value, duration or 0)
            else:
                await device.async_set_output(
                    output_type, int(body.get("FeatureIndex", 0)), value
                )
        except (BleakError, ButtplugProtocolError) as err:
            await self._send_error(message_id, ERROR_DEVICE, str(err))
            return
        self._dirty.add(device.address)
        await self._send(*ok(message_id))

    async def _handle_stop(self, message_id: int, body: dict[str, Any]) -> None:
        device_index = body.get("DeviceIndex")
        if device_index is None:
            devices = list(self._index_map.values())
        else:
            device = self._index_map.get(device_index)
            devices = [device] if device is not None else []
        for device in devices:
            try:
                await device.async_stop_all()
            except BleakError as err:
                _LOGGER.debug("stop failed: %s", err)
        await self._send(*ok(message_id))


def messages_device_entry(index: int, device: ButtplugDevice) -> dict[str, Any]:
    """Build a DeviceList entry for a connected device."""
    return device_entry(
        index,
        device.address,
        device.model_name or device.adv_name,
        device.definition,
    )
