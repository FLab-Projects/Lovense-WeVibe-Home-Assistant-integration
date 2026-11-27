"""Optional Buttplug v4 WebSocket server for game and video-sync clients.

Clients that speak the Buttplug protocol (games, script players) connect to
``ws://<home-assistant>:<port>/[<token>]`` and control the toys connected to
Home Assistant, just as they would with Intiface Central.

Security model
- Disabled unless the user adds the "Buttplug server" entry.
- Listens on its own port, never on Home Assistant's HTTP port, so it is not
  reachable through Home Assistant Cloud or a reverse proxy for HA.
- Rejects non-local client addresses by default and can require a secret
  token in the URL path (Buttplug itself has no authentication).
- Every value passes through the toy's max-level cap; outputs a session
  touched are stopped when the client disconnects.
"""

from __future__ import annotations

import contextlib
import hmac
import ipaddress
import logging
from typing import Any

from aiohttp import WSMsgType, web
from bleak.exc import BleakError
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import (
    CONF_ENTRY_TYPE,
    DOMAIN,
    ENTRY_TYPE_TOY,
    SIGNAL_TOY_CONNECTION,
)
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
from .runtime import ToyRuntime
from .toy import POSITION_TYPE, Toy, ToyNotConnectedError

_LOGGER = logging.getLogger(__name__)

MAX_MESSAGE_SIZE = 64 * 1024


def is_local_address(remote: str | None) -> bool:
    """True for loopback, private and link-local client addresses."""
    if not remote:
        return False
    try:
        address = ipaddress.ip_address(remote)
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    return address.is_loopback or address.is_private or address.is_link_local


def loaded_toys(hass: HomeAssistant) -> list[ToyRuntime]:
    """Runtime data of every loaded toy entry."""
    return [
        entry.runtime_data
        for entry in hass.config_entries.async_loaded_entries(DOMAIN)
        if entry.data.get(CONF_ENTRY_TYPE) == ENTRY_TYPE_TOY
    ]


class ButtplugServer:
    """aiohttp WebSocket server on a dedicated port."""

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        port: int,
        token: str,
        require_token: bool,
        local_only: bool,
    ) -> None:
        self.hass = hass
        self.port = port
        self._token = token
        self.require_token = require_token
        self.local_only = local_only
        self._runner: web.AppRunner | None = None
        self._sessions: set[ButtplugSession] = set()

    @property
    def client_count(self) -> int:
        return len(self._sessions)

    async def async_start(self) -> None:
        """Bind the port; raises OSError when it is taken."""
        app = web.Application()
        app.router.add_get("/", self._async_handle)
        app.router.add_get("/{token}", self._async_handle)
        runner = web.AppRunner(app, access_log=None, handle_signals=False)
        await runner.setup()
        try:
            await web.TCPSite(runner, host=None, port=self.port).start()
        except OSError:
            await runner.cleanup()
            raise
        self._runner = runner
        _LOGGER.info("Buttplug server listening on port %d", self.port)

    async def async_stop(self) -> None:
        for session in list(self._sessions):
            await session.async_close()
        if self._runner is not None:
            await self._runner.cleanup()
            self._runner = None

    async def _async_handle(self, request: web.Request) -> web.StreamResponse:
        if self.local_only and not is_local_address(request.remote):
            _LOGGER.warning("Buttplug server: rejected non-local client %s", request.remote)
            raise web.HTTPForbidden
        if self.require_token and not hmac.compare_digest(
            request.match_info.get("token", ""), self._token
        ):
            _LOGGER.warning("Buttplug server: rejected client %s (bad token)", request.remote)
            raise web.HTTPForbidden

        websocket = web.WebSocketResponse(heartbeat=30, max_msg_size=MAX_MESSAGE_SIZE)
        await websocket.prepare(request)
        session = ButtplugSession(self.hass, websocket)
        self._sessions.add(session)
        try:
            await session.async_run()
        finally:
            self._sessions.discard(session)
        return websocket


class ButtplugSession:
    """One client connection: handshake, enumeration and command translation."""

    def __init__(self, hass: HomeAssistant, websocket: web.WebSocketResponse) -> None:
        self._hass = hass
        self._ws = websocket
        self._handshaken = False
        self._client_name = "unknown"
        #: stable device indices for the whole session
        self._indices: dict[str, int] = {}
        self._index_map: dict[int, ToyRuntime] = {}
        self._wants_device_events = False
        self._touched: set[str] = set()
        self._unsub: CALLBACK_TYPE | None = None
        self._closed = False

    async def async_run(self) -> None:
        self._unsub = async_dispatcher_connect(
            self._hass, SIGNAL_TOY_CONNECTION, self._async_on_toy_connection
        )
        try:
            async for message in self._ws:
                if message.type == WSMsgType.TEXT:
                    await self._async_handle_text(message.data)
                elif message.type in (WSMsgType.CLOSED, WSMsgType.ERROR):
                    break
                if self._closed:
                    break
        finally:
            await self.async_close()

    async def async_close(self) -> None:
        """Fail-safe: stop every toy this session drove."""
        if self._closed:
            return
        self._closed = True
        if self._unsub is not None:
            self._unsub()
            self._unsub = None
        for runtime in loaded_toys(self._hass):
            if runtime.toy.address in self._touched:
                await runtime.player.async_stop()
        self._touched.clear()
        if not self._ws.closed:
            await self._ws.close()
        _LOGGER.debug("Buttplug server: %s disconnected", self._client_name)

    # -- frames ------------------------------------------------------------------

    async def _async_send(self, name: str, body: dict[str, Any]) -> None:
        if self._ws.closed:
            return
        with contextlib.suppress(ConnectionResetError, RuntimeError):
            await self._ws.send_str(encode([(name, body)]))

    async def _async_handle_text(self, data: str) -> None:
        try:
            messages = parse(data)
        except (ValueError, TypeError) as err:
            await self._async_send(*error(0, ERROR_MSG, f"malformed frame: {err}"))
            return
        for message_type, body in messages:
            try:
                message_id = int(body.get("Id", 0))
            except TypeError, ValueError:
                message_id = 0
            try:
                await self._async_dispatch(message_type, message_id, body)
            except (KeyError, TypeError, ValueError) as err:
                await self._async_send(*error(message_id, ERROR_MSG, f"malformed message: {err}"))

    async def _async_dispatch(
        self, message_type: str, message_id: int, body: dict[str, Any]
    ) -> None:
        if message_type == "RequestServerInfo":
            await self._async_handshake(message_id, body)
            return
        if not self._handshaken:
            await self._async_send(
                *error(message_id, ERROR_INIT, "RequestServerInfo must be sent first")
            )
            return
        if message_type == "Ping":
            await self._async_send(*ok(message_id))
        elif message_type == "RequestDeviceList":
            self._wants_device_events = True
            await self._async_send(*device_list(message_id, self._device_entries()))
        elif message_type in ("StartScanning", "StopScanning"):
            # Toys are discovered by Home Assistant; scanning is a no-op.
            await self._async_send(*ok(message_id))
        elif message_type == "OutputCmd":
            await self._async_output(message_id, body)
        elif message_type == "StopCmd":
            await self._async_stop(message_id, body)
        elif message_type == "Disconnect":
            await self._async_send(*ok(message_id))
            await self.async_close()
        else:
            await self._async_send(*error(message_id, ERROR_MSG, f"unknown message {message_type}"))

    async def _async_handshake(self, message_id: int, body: dict[str, Any]) -> None:
        self._client_name = str(body.get("ClientName", "unknown"))
        if int(body.get("ProtocolVersionMajor", 0)) != PROTOCOL_MAJOR:
            await self._async_send(
                *error(
                    message_id,
                    ERROR_INIT,
                    f"this server speaks Buttplug v{PROTOCOL_MAJOR}",
                )
            )
            await self.async_close()
            return
        self._handshaken = True
        await self._async_send(*server_info(message_id))
        _LOGGER.debug("Buttplug server: handshake with %s", self._client_name)

    # -- devices -----------------------------------------------------------------

    def _device_entries(self) -> list[dict[str, Any]]:
        self._index_map = {}
        entries = []
        for runtime in sorted(loaded_toys(self._hass), key=lambda r: r.toy.address):
            toy = runtime.toy
            if not toy.connected:
                continue
            index = self._indices.setdefault(toy.address, len(self._indices))
            self._index_map[index] = runtime
            entries.append(device_entry(index, toy.address, toy.model_name, _outputs(toy)))
        return entries

    @callback
    def _async_on_toy_connection(self, _toy: Toy) -> None:
        if not self._wants_device_events or self._closed:
            return
        entries = self._device_entries()
        self._hass.async_create_background_task(
            self._async_send(*device_list(0, entries)), f"{DOMAIN} buttplug device list"
        )

    # -- commands ----------------------------------------------------------------

    async def _async_output(self, message_id: int, body: dict[str, Any]) -> None:
        runtime = self._index_map.get(int(body["DeviceIndex"]))
        if runtime is None or not runtime.toy.connected:
            await self._async_send(*error(message_id, ERROR_DEVICE, "no device with that index"))
            return
        toy = runtime.toy
        feature_index = int(body.get("FeatureIndex", 0))
        output_type, value, duration = parse_output_command(body.get("Command", {}))
        known = {(o["type"], int(o["index"])) for o in toy.outputs}
        if (output_type, feature_index) not in known:
            await self._async_send(
                *error(message_id, ERROR_DEVICE, f"no {output_type} at feature {feature_index}")
            )
            return
        try:
            runtime.player.async_stop_patterns()
            if output_type == POSITION_TYPE:
                toy.async_set_position(value, duration or 0)
            else:
                # Drive the output directly: game clients send tens of values
                # per second, which must not churn slider states (recorder).
                toy.require_link()
                toy.async_apply_output(output_type, feature_index, value)
        except (ToyNotConnectedError, ButtplugProtocolError, BleakError) as err:
            await self._async_send(*error(message_id, ERROR_DEVICE, str(err) or "device error"))
            return
        self._touched.add(toy.address)
        await self._async_send(*ok(message_id))

    async def _async_stop(self, message_id: int, body: dict[str, Any]) -> None:
        if body.get("DeviceIndex") is None:
            runtimes = list(self._index_map.values())
        else:
            runtime = self._index_map.get(int(body["DeviceIndex"]))
            runtimes = [runtime] if runtime is not None else []
        for runtime in runtimes:
            await runtime.player.async_stop()
        await self._async_send(*ok(message_id))


def _outputs(toy: Toy) -> list[dict[str, Any]]:
    """Outputs with ranges already limited by the user's max level."""
    result = []
    for output in toy.outputs:
        index = int(output["index"])
        if output["type"] == POSITION_TYPE:
            low, high = toy.output_range(output["type"], index)
        else:
            low, high = toy.user_range(output["type"], index)
        result.append({"type": output["type"], "index": index, "range": [low, high]})
    return result
