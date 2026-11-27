"""Connection layer for one device over HA's Bluetooth stack.

Plays the role of a Buttplug "Hardware Manager": owns the Bleak client,
GATT notify subscription, reply accumulation and keepalive. Works with
local adapters and ESPHome Bluetooth proxies alike, because HA routes the
connection through whatever scanner last saw the device.

Brand-specific behaviour lives in the protocol modules (lovense/, wevibe/);
this layer only speaks generic GATT plus the ButtplugProtocol interface.
"""

from __future__ import annotations

import asyncio
import contextlib
import importlib
import logging
import time
from collections import deque
from collections.abc import Callable
from datetime import datetime
from typing import Any

from bleak import BleakError
from bleak.exc import BleakDeviceNotFoundError

try:
    from bleak_retry_connector import establish_connection
except ImportError:  # pragma: no cover - HA always ships it
    establish_connection = None  # type: ignore[assignment]

from homeassistant.components import bluetooth as ha_bluetooth
from homeassistant.core import HomeAssistant

from .const import (
    CMD_REPLY_TIMEOUT,
    DEFAULT_MAX_LEVEL,
    DISCOVERY_RETRY_DELAY,
    IDENTIFY_RETRIES,
    IDENTIFY_RETRY_DELAY,
    MAX_PRESETS,
    PING_INTERVAL,
    PING_MAX_FAILURES,
    RECONNECT_BACKOFF,
)
from .device_configs import BRAND_CONFIGS
from .lovense import LovenseProtocol, LovenseResponseAccumulator, parse_battery
from .protocols import ButtplugProtocol, ButtplugProtocolError
from .wevibe import WeVibe8BitProtocol, WeVibeChorusProtocol, WeVibeProtocol

_LOGGER = logging.getLogger(__name__)


def _bleak_client_class() -> type:
    """Locate the HA bleak client wrapper across supported HA versions.

    Newer HA ships the wrappers in the home_assistant_bluetooth (habluetooth)
    package; older versions keep them in the bluetooth integration itself.
    """
    for module_name, class_names in (
        ("habluetooth", ("HaBleakClientWrapper",)),
        ("home_assistant_bluetooth.wrappers", ("HaBleakClientWrapper",)),
        ("home_assistant_bluetooth", ("HaBleakClientWrapper",)),
        (
            "homeassistant.components.bluetooth.wrappers",
            ("BleakClientWithConnection", "HaBleakClientWrapper"),
        ),
    ):
        try:
            module = importlib.import_module(module_name)
        except ImportError:
            continue
        for class_name in class_names:
            if hasattr(module, class_name):
                return getattr(module, class_name)
    raise RuntimeError(
        "Could not find a Home Assistant bleak client wrapper "
        "(habluetooth or homeassistant.components.bluetooth.wrappers)"
    )


def create_protocol(
    brand: str,
    device_def: dict[str, Any],
    model_key: str | None = None,
) -> ButtplugProtocol:
    """Instantiate the protocol handler for a brand."""
    brand_config = BRAND_CONFIGS.get(brand, BRAND_CONFIGS["lovense"])
    if brand == "wevibe":
        return WeVibeProtocol(device_def, model_key, brand_config)
    if brand == "wevibe-8bit":
        return WeVibe8BitProtocol(device_def, model_key, brand_config)
    if brand == "wevibe-chorus":
        return WeVibeChorusProtocol(device_def, model_key, brand_config)
    return LovenseProtocol(device_def, model_key, brand_config)


class ButtplugDevice:
    """One toy: connection, identification, commands and reconnect logic."""

    def __init__(
        self,
        hass: HomeAssistant,
        address: str,
        adv_name: str | None = None,
        brand: str = "lovense",
    ) -> None:
        self.hass = hass
        self.address = address
        self.adv_name = adv_name
        self.brand = brand
        self._brand_config = BRAND_CONFIGS.get(brand, BRAND_CONFIGS["lovense"])

        # Device definition may be replaced after identification.
        self.definition: dict[str, Any] = self._brand_config["defaults"]
        self.protocol: ButtplugProtocol = create_protocol(
            self.brand, self.definition, None
        )
        self.model_name: str | None = None
        self.firmware_version: int | None = None
        self.mac_address: str | None = None

        self.connected = False
        self._client: Any | None = None
        self._tx_uuid: str | None = None
        self._rx_uuid: str | None = None
        self._service_uuid: str | None = None
        self._accumulator = LovenseResponseAccumulator()
        self._reply_lock = asyncio.Lock()
        self._reply_future: asyncio.Future[str] | None = None
        self._last_write = 0.0
        self._ping_failures = 0

        self._state_listeners: dict[int, Callable[[], None]] = {}
        self._listener_seq = 0
        self._stop_listeners: dict[int, Callable[[str | None], None]] = {}
        self._pattern_mode_listeners: list[Callable[[str], None]] = []
        self._pattern_config_listeners: list[Callable[[], None]] = []
        self._pattern_paused = False
        self._pattern_engine: Any | None = None
        self._current_preset_name: str | None = None
        self._tasks: set[asyncio.Task[Any]] = set()
        #: recent GATT traffic (tx/rx), exposed in diagnostics
        self._history: deque[tuple[str, str, str]] = deque(maxlen=50)
        #: generated-pattern configuration and task
        self._pattern_config: dict[str, Any] = {
            "mode": "off",
            "intensity": 10.0,
            "speed": 1.0,
            "smoothness": 0.5,
        }
        self._pattern_outputs_enabled: dict[str, bool] = {}
        self._custom_levels: list[int] = []
        self._presets: list[dict[str, Any]] = []
        self._custom_levels_callback: Callable[[list[int]], None] | None = None
        self._presets_saved_listeners: dict[int, Callable[[], None]] = {}
        self._auto_stop_task: asyncio.Task[Any] | None = None
        self._power_scale = 1.0
        self._power_scale_listeners: list[Callable[[], None]] = []
        self._generated_task: asyncio.Task[Any] | None = None
        self._pattern_task: asyncio.Task[Any] | None = None
        self._movement_task: asyncio.Task[Any] | None = None
        self._reconnect_task: asyncio.Task[Any] | None = None
        self._closed = False

        # Stroker settings: seconds used for a position move (0 = instant).
        self.position_time_s = 0.0

        #: user cap for output magnitudes (options flow); 1..20
        self.max_level: int = DEFAULT_MAX_LEVEL

    # -- task plumbing ----------------------------------------------------

    def _start_task(self, coro: Any) -> asyncio.Task[Any]:
        task = self.hass.loop.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    def set_state_callback(self, callback: Callable[[], None]) -> None:
        """Register a connect/disconnect listener (legacy single-slot API)."""
        self.add_state_listener(callback)

    def add_state_listener(self, callback: Callable[[], None]) -> Callable[[], None]:
        """Register a connect/disconnect listener; returns an unregister callable."""
        self._listener_seq += 1
        seq = self._listener_seq
        self._state_listeners[seq] = callback

        def remove() -> None:
            self._state_listeners.pop(seq, None)

        return remove

    def add_pattern_mode_listener(
        self, callback: Callable[[str], None]
    ) -> Callable[[], None]:
        """Notified whenever the pattern mode changes; returns an unregister."""
        self._pattern_mode_listeners.append(callback)

        def remove() -> None:
            if callback in self._pattern_mode_listeners:
                self._pattern_mode_listeners.remove(callback)

        return remove

    def add_pattern_config_listener(
        self, callback: Callable[[], None]
    ) -> Callable[[], None]:
        """Notified when intensity/speed/smoothness change; returns an unregister."""
        self._pattern_config_listeners.append(callback)

        def remove() -> None:
            if callback in self._pattern_config_listeners:
                self._pattern_config_listeners.remove(callback)

        return remove

    def _notify_pattern_mode(self, mode: str) -> None:
        for callback in list(self._pattern_mode_listeners):
            callback(mode)

    def _notify_pattern_config(self) -> None:
        for callback in list(self._pattern_config_listeners):
            callback()

    def add_stop_listener(
        self, callback: Callable[[str | None], None]
    ) -> Callable[[], None]:
        """Notified after stop/power-off/switches; arg = output type or None."""
        self._listener_seq += 1
        seq = self._listener_seq
        self._stop_listeners[seq] = callback

        def remove() -> None:
            self._stop_listeners.pop(seq, None)

        return remove

    def _notify_stop(self, output_type: str | None) -> None:
        for callback in list(self._stop_listeners.values()):
            callback(output_type)

    @property
    def last_write_ago_s(self) -> float | None:
        """Seconds since the last GATT write (None when nothing was written)."""
        if not self._last_write:
            return None
        return round(time.monotonic() - self._last_write, 1)

    @property
    def resolved_service_uuid(self) -> str | None:
        """GATT service UUID the device actually uses (for reconnect matchers)."""
        return self._service_uuid

    @property
    def command_history(self) -> list[tuple[str, str, str]]:
        """Recent (time, direction, payload) GATT traffic for diagnostics."""
        return list(self._history)

    def _record(self, direction: str, payload: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self._history.append((timestamp, direction, payload))

    @staticmethod
    def _payload_repr(data: bytes) -> str:
        try:
            return repr(data.decode("ascii"))
        except UnicodeDecodeError:
            return data.hex()

    def _notify_state(self) -> None:
        for callback in list(self._state_listeners.values()):
            callback()

    # -- connection lifecycle ---------------------------------------------

    async def async_connect(self) -> None:
        """Connect, resolve the UART characteristics and identify the device."""
        ble_device = ha_bluetooth.async_ble_device_from_address(
            self.hass, self.address, connectable=True
        )
        if ble_device is None:
            raise BleakDeviceNotFoundError(self.address)

        client_class = _bleak_client_class()
        client: Any | None = None
        try:
            if establish_connection is not None:
                # HA-recommended path: retries transient connect failures
                # (proxy slots, stale caches) and silences the wrapper warning.
                client = await establish_connection(
                    client_class,
                    ble_device,
                    self.address,
                    disconnected_callback=self._ble_disconnected,
                    max_attempts=2,
                    timeout=10.0,
                )
            else:  # pragma: no cover - old HA without the package
                client = client_class(
                    ble_device,
                    disconnected_callback=self._ble_disconnected,
                    timeout=10.0,
                )
            self._client = client
            await self._resolve_characteristics(client)
            if self._rx_uuid is not None:
                await client.start_notify(self._rx_uuid, self._on_notification)
            self.connected = True
            self._last_write = time.monotonic()
            if self.protocol.initialize_commands():
                await self._send_commands(self.protocol.initialize_commands())
            await self._identify()
        except BaseException:
            # includes asyncio.CancelledError (wait_for timeout): release a
            # half-established connection before re-raising.
            self.connected = False
            self._client = None
            if client is not None:
                with contextlib.suppress(Exception):
                    await client.disconnect()
            raise

        self._notify_state()
        self._start_task(self._keepalive_loop())
        if self.protocol.supports_linear_movement():
            self._ensure_movement_loop()
        _LOGGER.debug(
            "%s: connected, model=%s fw=%s brand=%s variant=%s",
            self.address,
            self.model_name,
            self.firmware_version,
            self.brand,
            self.protocol.variant,
        )

    async def _resolve_characteristics(self, client: Any) -> None:
        """Find the brand's UART service among the device's GATT services.

        Uses a fresh service discovery (client.get_services()) so a stale
        service cache on the client/proxy cannot hide the characteristics.
        Falls back to the brand's dynamic UUID pattern for services that are
        not in the static table (Lovense 3rd-generation variable UUIDs).
        Freshly connected devices behind proxies occasionally deliver their
        service list a moment late, so one retry is attempted.
        """
        services, services_map = await self._discover_services(client)
        if await self._try_resolve(services, services_map):
            return

        await asyncio.sleep(DISCOVERY_RETRY_DELAY)
        services, services_map = await self._discover_services(client)
        if await self._try_resolve(services, services_map):
            return

        discovered = list(self._iter_service_uuids(services, services_map))
        _LOGGER.warning(
            "%s: no %s UART service found; discovered services: %s",
            self.address,
            self.brand,
            discovered,
        )
        raise BleakError(f"{self.address}: no {self.brand} UART service found")

    async def _discover_services(self, client: Any) -> tuple[Any, Any]:
        """Service discovery result.

        bleak 3.x performs discovery inside connect() and exposes it via the
        ``services`` property (there is no get_services()); older bleak has
        get_services(). Either may raise/absent, so degrade gracefully.
        """
        services = None
        try:
            services = await client.get_services()
        except (BleakError, AttributeError):
            services = None
        if services is None:
            try:
                services = client.services
            except (BleakError, AttributeError):
                services = None
        if services is None:
            return None, None
        return services, getattr(services, "services", None)

    async def _try_resolve(self, services: Any, services_map: Any) -> bool:
        """Resolve tx/rx from the static table or the dynamic UUID pattern."""
        # 1) static table first
        for service_uuid, chars in self.protocol.service_candidates().items():
            tx_uuid = chars.get("tx")
            rx_uuid = chars.get("rx")
            service = self._find_service(services, services_map, service_uuid)
            if service is None:
                continue
            try:
                tx_char = service.get_characteristic(tx_uuid) if tx_uuid else None
                rx_char = service.get_characteristic(rx_uuid) if rx_uuid else None
            except BleakError:
                continue
            if tx_char is not None:
                self._tx_uuid = tx_uuid
                self._rx_uuid = rx_uuid if rx_char is not None else None
                self._service_uuid = service_uuid
                return True

        # 2) dynamic pattern: inspect every discovered service
        for service_uuid in self._iter_service_uuids(services, services_map):
            chars = self.protocol.dynamic_tx_rx(service_uuid)
            if chars is None:
                continue
            service = self._find_service(services, services_map, service_uuid)
            if service is None:
                continue
            try:
                tx_char = service.get_characteristic(chars["tx"])
                rx_char = service.get_characteristic(chars["rx"])
            except BleakError:
                continue
            if tx_char is not None:
                self._tx_uuid = chars["tx"]
                self._rx_uuid = chars["rx"] if rx_char is not None else None
                self._service_uuid = service_uuid
                return True

        # 3) quirky single-characteristic UARTs (LVS-Gateway-style devices):
        #    the service and the characteristic share the same UUID.
        candidates = set(self.protocol.service_candidates())
        for service_uuid in self._iter_service_uuids(services, services_map):
            if service_uuid not in candidates and self.protocol.dynamic_tx_rx(
                service_uuid
            ) is None:
                continue
            service = self._find_service(services, services_map, service_uuid)
            if service is None:
                continue
            try:
                char = service.get_characteristic(service_uuid)
            except BleakError:
                continue
            if char is not None:
                self._tx_uuid = service_uuid
                self._rx_uuid = service_uuid
                self._service_uuid = service_uuid
                _LOGGER.debug(
                    "%s: using single-characteristic UART mode", self.address
                )
                return True
        return False

    @staticmethod
    def _find_service(services: Any, services_map: Any, service_uuid: str) -> Any:
        if services is None and services_map is None:
            return None
        try:
            if services is not None and hasattr(services, "get_service"):
                # bleak >= 2.x: get_service accepts a UUID string
                return services.get_service(service_uuid)
            if isinstance(services_map, dict):
                direct = services_map.get(service_uuid)
                if direct is not None:
                    return direct
                # bleak 3.x keys the map by handle: search values by uuid
                for candidate in services_map.values():
                    if getattr(candidate, "uuid", None) == service_uuid:
                        return candidate
        except BleakError:
            return None
        return None

    @staticmethod
    def _iter_service_uuids(services: Any, services_map: Any) -> list[str]:
        """All discovered service UUIDs, regardless of the bleak-era layout.

        bleak 3.x maps handles (int) -> services, older collections map
        UUIDs -> services; in both cases the value has a .uuid attribute.
        """
        if services_map is not None and isinstance(services_map, dict):
            items = services_map.values()
        elif services is not None:
            items = services
        else:
            items = []
        uuids: list[str] = []
        for item in items:
            uuid = getattr(item, "uuid", None)
            if uuid is None and isinstance(item, str):
                uuid = item
            if isinstance(uuid, str) and uuid not in uuids:
                uuids.append(uuid)
        return uuids

    async def _identify(self) -> None:
        """Run the brand identification exchange, then apply the definition."""
        if not self.protocol.identifies_device:
            self._apply_fallback_definition()
            return

        for _attempt in range(IDENTIFY_RETRIES):
            reply = None
            for command in self.protocol.identify_commands():
                reply = await self._write_reply(command, IDENTIFY_RETRY_DELAY + 0.5)
            if not reply:
                continue
            model_key, version, mac = self.protocol.apply_identify_reply(reply)
            if model_key is not None:
                self._apply_definition(model_key)
                self.firmware_version = version
                self.mac_address = mac
                return

        self._apply_fallback_definition()
        _LOGGER.warning(
            "%s: device did not answer identification, using name: %s",
            self.address,
            self.model_name,
        )

    def _apply_fallback_definition(self) -> None:
        model_key = self.protocol.identify_fallback(self.adv_name)
        if model_key in self._brand_config.get("devices", {}):
            self._apply_definition(model_key)

    def _apply_definition(self, model_key: str) -> None:
        devices = self._brand_config.get("devices", {})
        self.definition = devices.get(model_key, self._brand_config["defaults"])
        self.protocol = create_protocol(self.brand, self.definition, model_key)
        self.model_name = self.definition.get("name") or self.adv_name

    # -- GATT plumbing ----------------------------------------------------

    def _on_notification(self, _characteristic: Any, data: bytearray) -> None:
        """Bleak notification callback (may run on another thread)."""
        self.hass.loop.call_soon_threadsafe(self._handle_notification, bytes(data))

    def _handle_notification(self, data: bytes) -> None:
        for reply in self._accumulator.feed(data):
            self._record("rx", repr(reply))
            _LOGGER.debug("%s << %r", self.address, reply)
            if self._reply_future is not None and not self._reply_future.done():
                self._reply_future.set_result(reply)

    def _write_response_flag(self) -> bool:
        """Whether writes need a GATT acknowledgement.

        Normal Lovense uses write-without-response; single-characteristic
        UARTs (LVS-Gateway style) declare plain WRITE and need the ack.
        """
        return self.protocol.write_ack_mode or self._tx_uuid == self._rx_uuid

    async def _write_reply(self, data: bytes, timeout: float) -> str | None:
        """Write a command and wait for the first ';'-terminated reply."""
        async with self._reply_lock:
            client = self._client
            if client is None or not self.connected:
                raise BleakError(f"{self.address}: not connected")
            future: asyncio.Future[str] = self.hass.loop.create_future()
            self._reply_future = future
            self._last_write = time.monotonic()
            try:
                await client.write_gatt_char(
                    self._tx_uuid, data, response=self._write_response_flag()
                )
            except BleakError:
                self._reply_future = None
                raise
            self._record("tx", self._payload_repr(data))
            try:
                return await asyncio.wait_for(future, timeout)
            except TimeoutError:
                return None
            finally:
                self._reply_future = None

    async def _send_commands(self, commands: list[bytes]) -> None:
        """Write raw commands (fire-and-forget or GATT-acked per protocol)."""
        async with self._reply_lock:
            client = self._client
            if client is None or not self.connected:
                raise BleakError(f"{self.address}: not connected")
            for command in commands:
                await client.write_gatt_char(
                    self._tx_uuid, command, response=self._write_response_flag()
                )
                self._record("tx", self._payload_repr(command))
            self._last_write = time.monotonic()

    # -- device commands --------------------------------------------------

    def _stop_generated_patterns(self) -> None:
        """Cancel pattern loops and switch the mode to off (UI sync)."""
        if self._generated_task is not None and not self._generated_task.done():
            self._generated_task.cancel()
        if self._pattern_task is not None and not self._pattern_task.done():
            self._pattern_task.cancel()
        if self._pattern_config.get("mode") != "off":
            self._pattern_config["mode"] = "off"
            self._notify_pattern_mode("off")

    async def async_set_output(
        self, output_type: str, feature_index: int, value: float
    ) -> None:
        # static control and generated patterns are mutually exclusive:
        # moving a slider cancels any running pattern.
        self._stop_generated_patterns()
        await self._set_output_internal(output_type, feature_index, value)

    async def _set_output_internal(
        self, output_type: str, feature_index: int, value: float
    ) -> None:
        """Write an output WITHOUT cancelling patterns (pattern loops use it)."""
        if output_type in ("vibrate", "oscillate", "rotate", "constrict"):
            # User threshold: cap magnitude in both directions (rotate).
            value = max(-self.max_level, min(self.max_level, value))
        # the output's own range is the hard limit (WeVibe tops out at 15)
        low, high = self._output_range(output_type, feature_index)
        value = max(low, min(high, value))
        # global power scale (media player volume) applies to every output;
        # secondary outputs (air/rotation/oscillation) fall off quadratically
        # and cut to zero below 10% volume.
        if self._power_scale < 1.0:
            if output_type in ("rotate", "constrict", "oscillate"):
                if self._power_scale <= 0.1:
                    value = 0
                else:
                    value = round(value * self._power_scale * self._power_scale)
            else:
                value = round(value * self._power_scale)
        value = max(low, min(high, value))
        commands = self.protocol.set_output(output_type, feature_index, value)
        await self._send_commands(commands)

    def _output_range(self, output_type: str, feature_index: int) -> tuple[float, float]:
        """(low, high) of one output from the device definition."""
        for item in self.definition.get("outputs", []):
            if item["type"] == output_type and int(item["index"]) == feature_index:
                low, high = item.get("range") or (0, 20)
                return float(low), float(high)
        return -20.0, 20.0

    @property
    def power_scale(self) -> float:
        return self._power_scale

    def set_power_scale(self, scale: float) -> None:
        """Overall power multiplier (0-1) applied to every output."""
        self._power_scale = min(1.0, max(0.0, float(scale)))
        for callback in list(self._power_scale_listeners):
            callback()

    def add_power_scale_listener(
        self, callback: Callable[[], None]
    ) -> Callable[[], None]:
        self._power_scale_listeners.append(callback)

        def remove() -> None:
            if callback in self._power_scale_listeners:
                self._power_scale_listeners.remove(callback)

        return remove

    async def async_set_position(self, position: float) -> None:
        """Move a stroker to a linear position (duration from position_time_s)."""
        await self.async_set_position_duration(
            position, int(self.position_time_s * 1000)
        )

    async def async_set_position_duration(
        self, position: float, duration_ms: int
    ) -> None:
        """Move a stroker with an explicit duration (Buttplug server API)."""
        if not self.protocol.supports_linear_movement():
            _LOGGER.debug("%s: position command on non-stroker ignored", self.address)
            return
        self.protocol.set_position(int(position), int(duration_ms))
        self._ensure_movement_loop()

    def async_set_position_time(self, seconds: float) -> None:
        """Set how long a stroker position move should take (0 = instant)."""
        self.position_time_s = max(0.0, float(seconds))

    def _ensure_movement_loop(self) -> None:
        if self._movement_task is not None and not self._movement_task.done():
            return
        self._movement_task = self._start_task(self._linear_movement_loop())

    async def _linear_movement_loop(self) -> None:
        """Drive FSetSite steps toward the goal (port of update_linear_movement)."""
        last_goal = 0
        move_amount = 0
        current = 0
        while self.connected and not self._closed:
            protocol = self.protocol
            goal = protocol.position_goal
            if last_goal != goal:
                last_goal = goal
                # Move every 100ms, in that many chunks (Rust: duration/100, min 1).
                move_steps = max(1, protocol.position_duration_ms // 100)
                distance = goal - current
                move_amount = int(distance / move_steps)  # truncate like Rust i32
                if move_amount == 0:
                    move_amount = (distance > 0) - (distance < 0)
            if current == last_goal:
                await asyncio.sleep(0.1)
                continue
            current += move_amount
            if move_amount < 0:
                current = min(current, last_goal)
            else:
                current = max(current, last_goal)
            protocol.set_position_current(current)
            try:
                await self._send_commands([protocol.position_step_command(current)])
            except BleakError:
                return
            await asyncio.sleep(0.1)

    async def async_get_battery(self) -> int | None:
        command = self.protocol.battery_command()
        if command is None:
            return None
        reply = await self._write_reply(command, CMD_REPLY_TIMEOUT)
        if reply is None:
            return None
        return parse_battery(reply)

    async def async_stop_all(self) -> None:
        self._stop_generated_patterns()
        try:
            await self._send_commands(self.protocol.stop_all())
        except BleakError:
            pass
        # stop/power-off reset every slider through the listeners (always,
        # even when the device is already unreachable).
        self._notify_stop(None)

    async def async_power_off(self) -> None:
        """Tell the toy to power down; it will drop the connection itself."""
        command = self.protocol.power_off_command()
        if command is None:
            _LOGGER.debug("%s: power off not supported", self.address)
            return
        self._stop_generated_patterns()
        self._notify_stop(None)
        await self._send_commands([command])
        _LOGGER.info("%s: power off requested", self.address)

    async def async_preset(self, index: int) -> None:
        """Run a device-programmed pattern on loop (0 stops it)."""
        command = self.protocol.preset_command(index)
        if command is None:
            _LOGGER.debug("%s: presets not supported", self.address)
            return
        if index != 0:
            self._stop_generated_patterns()
        await self._send_commands([command])

    def async_run_pattern(self, levels: list[int], step: float) -> None:
        """Play a software vibration pattern (feature 0 vibrate)."""
        self._stop_generated_patterns()
        self._pattern_task = self._start_task(self._pattern_loop(levels, step))

    # -- generated patterns -----------------------------------------------

    def max_vibrate_level(self) -> int:
        """Top level of the first vibrate feature, capped by the user limit."""
        for output in self.definition.get("outputs", []):
            if output["type"] == "vibrate":
                _, high = output.get("range") or (0, 20)
                return min(int(high), self.max_level)
        return 0

    def supports_generated_patterns(self) -> bool:
        """True when the device has a vibrate feature to drive."""
        return any(
            output["type"] == "vibrate"
            for output in self.definition.get("outputs", [])
        )

    def pattern_outputs(self) -> list[tuple[str, int, int]]:
        """(type, index, max) of outputs the pattern loop can drive."""
        outputs: list[tuple[str, int, int]] = []
        for output in self.definition.get("outputs", []):
            output_type = output["type"]
            if output_type not in ("vibrate", "rotate", "constrict", "oscillate"):
                continue
            _, high = output.get("range") or (0, 20)
            outputs.append((output_type, int(output["index"]), int(high)))
        return outputs

    def set_pattern_output_enabled(self, output_type: str, enabled: bool) -> None:
        """Enable/disable an output inside the generated pattern loop.

        Disabling also stops that output right now (full off) and resets the
        corresponding slider through the stop listeners.
        """
        self._pattern_outputs_enabled[output_type] = bool(enabled)
        if enabled:
            self._ensure_generated_loop()
        else:
            self._notify_stop(output_type)
            self._start_task(self._stop_output_now(output_type))

    async def _stop_output_now(self, output_type: str) -> None:
        """Send zero to one output immediately (fire and forget)."""
        for item in self.definition.get("outputs", []):
            if item["type"] != output_type:
                continue
            try:
                await self._set_output_internal(output_type, int(item["index"]), 0)
            except (BleakError, ButtplugProtocolError):
                return
            return

    def pattern_output_enabled(self, output_type: str) -> bool:
        return self._pattern_outputs_enabled.get(output_type, True)

    @property
    def pattern_mode(self) -> str:
        return self._pattern_config["mode"]

    @property
    def pattern_intensity(self) -> float:
        return float(self._pattern_config["intensity"])

    @property
    def pattern_speed(self) -> float:
        return float(self._pattern_config["speed"])

    @property
    def pattern_smoothness(self) -> float:
        return float(self._pattern_config["smoothness"])

    def set_pattern_mode(self, mode: str) -> None:
        if mode != "off":
            # starting a generated pattern cancels one-shot service patterns
            if self._pattern_task is not None and not self._pattern_task.done():
                self._pattern_task.cancel()
            self._pattern_config["mode"] = mode
            self._ensure_generated_loop()
        else:
            self._pattern_config["mode"] = mode
        self._notify_pattern_mode(mode)

    def set_custom_pattern(self, levels: list[int]) -> None:
        """Store the user sequence for the 'custom' pattern mode."""
        self._custom_levels = [int(level) for level in levels]
        if self._custom_levels_callback is not None:
            self._custom_levels_callback(self._custom_levels)
        if self._pattern_config["mode"] == "custom":
            self._ensure_generated_loop()

    def set_custom_pattern_callback(
        self, callback: Callable[[list[int]], None] | None
    ) -> None:
        """Notified when the custom sequence changes (text entity sync)."""
        self._custom_levels_callback = callback

    @property
    def custom_pattern_levels(self) -> list[int]:
        return list(self._custom_levels)

    # -- pattern presets ----------------------------------------------------

    def set_presets(self, presets: list[dict[str, Any]]) -> None:
        """Replace the saved pattern presets ({name, levels} entries)."""
        self._presets = [
            {"name": str(item["name"]), "levels": [int(x) for x in item["levels"]]}
            for item in presets
        ]

    @property
    def presets(self) -> list[dict[str, Any]]:
        return [dict(item) for item in self._presets]

    @property
    def preset_pool(self) -> list[list[int]]:
        return [list(item["levels"]) for item in self._presets]

    def add_preset(self, levels: list[int], name: str | None = None) -> str:
        """Save a sequence as a preset; returns its name.

        With a name: overwrites an existing preset of the same name.
        Without one: auto-names it Preset N (cap MAX_PRESETS).
        """
        levels = [int(x) for x in levels]
        if name:
            name = str(name).strip()[:40]
            for item in self._presets:
                if item["name"] == name:
                    item["levels"] = levels
                    self._notify_presets_saved()
                    return name
            self._presets.append({"name": name, "levels": levels})
        else:
            if len(self._presets) >= MAX_PRESETS:
                raise ButtplugProtocolError(
                    f"preset limit reached ({MAX_PRESETS}); reuse a name to replace"
                )
            name = f"Preset {len(self._presets) + 1}"
            self._presets.append({"name": name, "levels": levels})
        self._notify_presets_saved()
        return name

    def load_preset(self, name: str) -> list[int]:
        """Load a saved preset into the custom sequence."""
        for item in self._presets:
            if item["name"] == name:
                self.set_custom_pattern(item["levels"])
                self._current_preset_name = name
                return list(item["levels"])
        return []

    def play_preset(self, name: str) -> None:
        """Load a preset and start playing it (media player integration)."""
        self.load_preset(name)
        self.set_pattern_mode("custom")

    def play_mode(self, mode: str) -> None:
        """Start a built-in pattern mode."""
        self.set_pattern_mode(mode)

    def next_preset(self) -> str | None:
        """Advance to the next saved preset; returns its name (or None).

        With fewer than two presets the buttons fall back to cycling the
        built-in modes so they always do something visible.
        """
        names = [item["name"] for item in self._presets]
        if len(names) < 2:
            return self._next_mode(1)
        try:
            index = names.index(self._current_preset_name)
        except ValueError:
            index = -1
        name = names[(index + 1) % len(names)]
        self.load_preset(name)
        return name

    def previous_preset(self) -> str | None:
        """Go back to the previous saved preset; returns its name (or None)."""
        names = [item["name"] for item in self._presets]
        if len(names) < 2:
            return self._next_mode(-1)
        try:
            index = names.index(self._current_preset_name)
        except ValueError:
            index = 0
        name = names[(index - 1) % len(names)]
        self.load_preset(name)
        return name

    def _next_mode(self, direction: int) -> str | None:
        """Cycle through the playable built-in modes (media player fallback)."""
        modes = [mode for mode in ("wave", "pulse", "ramp", "random")]
        current = self._pattern_config["mode"]
        try:
            index = modes.index(current)
        except ValueError:
            index = -1 if direction > 0 else 0
        mode = modes[(index + direction) % len(modes)]
        self.set_pattern_mode(mode)
        return mode

    @property
    def current_preset_name(self) -> str | None:
        return self._current_preset_name

    def set_pattern_paused(self, paused: bool) -> None:
        """Pause/resume the generated pattern loop."""
        self._pattern_paused = bool(paused)

    @property
    def pattern_paused(self) -> bool:
        return self._pattern_paused

    @property
    def pattern_position_s(self) -> float | None:
        """Position inside the current cycle (for the media progress bar)."""
        if self._pattern_engine is None:
            return None
        return round(self._pattern_engine.step_index * self._pattern_config["speed"], 1)

    @property
    def pattern_duration_s(self) -> float | None:
        """Length of one cycle for sequence-based modes, else None."""
        mode = self._pattern_config["mode"]
        if mode == "custom" and self._custom_levels:
            length = len(self._custom_levels)
        elif mode == "random_preset" and self._pattern_engine is not None:
            length = len(self._pattern_engine.custom_levels)
        else:
            return None
        return round(length * self._pattern_config["speed"], 1)

    def add_presets_saved_listener(self, callback: Callable[[], None]) -> Callable[[], None]:
        """Notified after presets change (storage persistence, UI refresh)."""
        self._listener_seq += 1
        seq = self._listener_seq
        self._presets_saved_listeners[seq] = callback

        def remove() -> None:
            self._presets_saved_listeners.pop(seq, None)

        return remove

    def _notify_presets_saved(self) -> None:
        for callback in list(self._presets_saved_listeners.values()):
            callback()

    # -- timer auto-stop -----------------------------------------------------

    async def async_vibrate_for(self, level: float, minutes: float) -> None:
        """Static vibration with an automatic stop after N minutes."""
        self._stop_generated_patterns()
        if self._auto_stop_task is not None and not self._auto_stop_task.done():
            self._auto_stop_task.cancel()
        await self._set_output_internal("vibrate", 0, level)
        self._auto_stop_task = self._start_task(
            self._auto_stop_after(minutes * 60.0)
        )

    async def _auto_stop_after(self, seconds: float) -> None:
        try:
            await asyncio.sleep(seconds)
        except asyncio.CancelledError:
            return
        if self.connected:
            await self.async_stop_all()

    def set_pattern_intensity(self, value: float) -> None:
        self._pattern_config["intensity"] = float(value)
        self._notify_pattern_config()
        self._ensure_generated_loop()

    def set_pattern_speed(self, value: float) -> None:
        self._pattern_config["speed"] = float(value)
        self._notify_pattern_config()
        self._ensure_generated_loop()

    def set_pattern_smoothness(self, percent: float) -> None:
        self._pattern_config["smoothness"] = float(percent) / 100.0
        self._ensure_generated_loop()

    def _ensure_generated_loop(self) -> None:
        if self._generated_task is not None and not self._generated_task.done():
            return
        self._generated_task = self._start_task(self._generated_pattern_loop())

    async def _generated_pattern_loop(self) -> None:
        """Tick the PatternEngine and write levels to every enabled output."""
        from .patterns import PatternEngine

        engine = PatternEngine(max_level=self.max_vibrate_level())
        self._pattern_engine = engine
        last_sent: dict[tuple[str, int], int] = {}
        paused_zeroed = False
        while self.connected and not self._closed:
            config = self._pattern_config
            mode_changed = engine.mode != config["mode"]
            engine.mode = config["mode"]
            engine.paused = self._pattern_paused
            if mode_changed:
                engine.step_index = 0
            engine.intensity = float(config["intensity"])
            engine.smoothness = float(config["smoothness"])
            engine.step_time = float(config["speed"])
            engine.custom_levels = self._custom_levels
            engine.preset_pool = self.preset_pool

            # Pause = the toy goes quiet (outputs zeroed once) while the
            # engine phase freezes; resume rewrites the current levels.
            if self._pattern_paused:
                if not paused_zeroed:
                    for output_type, index, high in self.pattern_outputs():
                        if not self.pattern_output_enabled(output_type) or high <= 0:
                            continue
                        try:
                            await self._set_output_internal(output_type, index, 0)
                        except BleakError:
                            return
                        last_sent[(output_type, index)] = 0
                    paused_zeroed = True
                await asyncio.sleep(0.1)
                continue
            if paused_zeroed:
                last_sent = {}
                paused_zeroed = False

            vib_max = max(1, self.max_vibrate_level())
            level = engine.next_level()
            rotate_level = engine.next_rotate_level()
            for output_type, index, high in self.pattern_outputs():
                if not self.pattern_output_enabled(output_type) or high <= 0:
                    continue
                if output_type == "vibrate":
                    value = level
                elif output_type == "rotate":
                    value = round(rotate_level * high / vib_max)
                else:
                    # constrict/oscillate follow the vibration wave, scaled
                    value = round(level * high / vib_max)
                key = (output_type, index)
                if value == last_sent.get(key):
                    continue
                try:
                    await self._set_output_internal(output_type, index, value)
                    last_sent[key] = value
                except BleakError:
                    return
            await asyncio.sleep(engine.step_time)

    async def _pattern_loop(self, levels: list[int], step: float) -> None:
        try:
            for level in levels:
                await self._set_output_internal("vibrate", 0, level)
                await asyncio.sleep(step)
            await self.async_stop_all()
        except asyncio.CancelledError:
            raise
        except BleakError as err:
            _LOGGER.debug("%s: pattern aborted: %s", self.address, err)

    # -- keepalive --------------------------------------------------------

    async def _keepalive_loop(self) -> None:
        """Ping idle devices so the connection stays alive through the proxy."""
        command = self.protocol.keepalive_command()
        if command is None:
            return
        while self.connected and not self._closed:
            await asyncio.sleep(PING_INTERVAL)
            if not self.connected or self._closed:
                return
            if time.monotonic() - self._last_write >= PING_INTERVAL:
                try:
                    reply = await self._write_reply(command, CMD_REPLY_TIMEOUT)
                except BleakError as err:
                    _LOGGER.debug("%s: keepalive write failed: %s", self.address, err)
                    await self._handle_disconnect()
                    return
                if reply is None:
                    self._ping_failures += 1
                    _LOGGER.debug(
                        "%s: keepalive ping %d failed",
                        self.address,
                        self._ping_failures,
                    )
                    if self._ping_failures >= PING_MAX_FAILURES:
                        _LOGGER.info("%s: unresponsive, reconnecting", self.address)
                        await self._handle_disconnect()
                        return
                else:
                    self._ping_failures = 0

    # -- disconnect / reconnect -------------------------------------------

    def _ble_disconnected(self, _client: Any) -> None:
        """Bleak disconnected callback (may run on another thread)."""
        self.hass.loop.call_soon_threadsafe(
            self._start_task, self._handle_disconnect()
        )

    async def _handle_disconnect(self) -> None:
        if not self.connected:
            return
        _LOGGER.info("%s: disconnected", self.address)
        self.connected = False
        client = self._client
        self._client = None
        self._reply_future = None
        if self._pattern_task is not None and not self._pattern_task.done():
            self._pattern_task.cancel()
        if client is not None:
            with contextlib.suppress(BleakError):
                await client.disconnect()
        self._notify_state()
        self.kick_reconnect()

    def kick_reconnect(self) -> None:
        """Start a reconnect cycle (no-op when already connected/trying)."""
        if self._closed or self.connected:
            return
        if self._reconnect_task is not None and not self._reconnect_task.done():
            return
        self._reconnect_task = self._start_task(self._reconnect_loop())

    async def _reconnect_loop(self) -> None:
        self._ping_failures = 0
        for delay in RECONNECT_BACKOFF:
            if self._closed or self.connected:
                return
            await asyncio.sleep(delay)
            if self._closed or self.connected:
                return
            if (
                ha_bluetooth.async_last_service_info(
                    self.hass, self.address, connectable=True
                )
                is None
            ):
                _LOGGER.debug(
                    "%s: no recent advertisement, waiting for one", self.address
                )
                return
            try:
                await self.async_connect()
            except (TimeoutError, BleakError, BleakDeviceNotFoundError) as err:
                _LOGGER.debug("%s: reconnect attempt failed: %s", self.address, err)
                continue
            _LOGGER.info("%s: reconnected", self.address)
            self._notify_state()
            return

    # -- shutdown ---------------------------------------------------------

    async def async_shutdown(self) -> None:
        """Stop outputs, cancel tasks and drop the connection."""
        self._closed = True
        for task in list(self._tasks):
            task.cancel()
        if self.connected and self._client is not None:
            try:
                await self.async_stop_all()
            except BleakError:
                pass
            client = self._client
            self._client = None
            try:
                await client.disconnect()
            except BleakError:
                pass
        self.connected = False
        _LOGGER.debug("%s: shut down", self.address)
