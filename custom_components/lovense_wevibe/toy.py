"""One toy: connection lifecycle, identification and output control.

The toy object exists for the whole life of its config entry; the BLE link
comes and goes. Entities are built from the stored model, so setup never
waits for the toy to be switched on.

Connection policy
- An advertisement from the toy (any local adapter or proxy) starts an
  attempt immediately; failures back off (RECONNECT_BACKOFF) with a timer.
- An attempt is only made when the toy has advertised since the last attempt
  (or since the link dropped): a toy that is off costs no proxy time, and one
  that comes back is found within ADVERT_POLL seconds even when HA keeps
  quiet about it (it only calls back on advertisements that changed).
- Everything bound to a link (keepalive, battery polling, stroker movement,
  output flushes) runs as a session task and is cancelled when it drops.
- On disconnect all outputs are considered off: requested levels reset to 0
  and pattern playback stops. Nothing resumes on its own after a reconnect.
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable, Coroutine
import contextlib
import logging
import time
from typing import Any

from bleak import BleakClient
from bleak.exc import BleakError
from bleak_retry_connector import BleakOutOfConnectionSlotsError
from homeassistant.components import bluetooth
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_call_later

from . import catalog
from .connection import History, ToyLink, async_open_link
from .const import (
    ADVERT_POLL,
    BATTERY_INTERVAL,
    BATTERY_RETRY,
    BATTERY_ZERO_CHECKS,
    CONNECT_TIMEOUT,
    DEFAULT_MAX_LEVEL,
    DOMAIN,
    IDENTIFY_ATTEMPTS,
    IDENTIFY_TIMEOUT,
    MIN_WRITE_INTERVAL,
    MOVEMENT_TICK,
    PING_INTERVAL,
    PING_MAX_FAILURES,
    PROGRAM_CHUNK_INTERVAL,
    RECONNECT_BACKOFF,
    REQUEST_TIMEOUT,
    SIGNAL_TOY_CONNECTION,
)
from .protocols import ButtplugProtocolError, Request

_LOGGER = logging.getLogger(__name__)

OutputKey = tuple[str, int]

#: output types limited by the user's max level and shaped for perception
_CAPPED_TYPES = frozenset({"vibrate", "oscillate", "rotate", "constrict"})
#: the max level is given on the Lovense 0-20 scale and applies proportionally
MAX_LEVEL_SCALE = 20
#: default start level: the smallest non-zero output, as a share of the range
DEFAULT_START_LEVEL = 0.15
#: the air pump needs time to inflate or deflate; faster changes are held back
#: (switching off always goes out at once)
SLOW_OUTPUT_INTERVAL = {"constrict": 1.5}
POSITION_TYPE = "hw_position_with_duration"


def parse_motion(reply: str) -> list[int] | None:
    """``GEF008312ED00`` -> [0x00EF, 0x1283, 0x00ED] (three little-endian words)."""
    body = reply[1:].rstrip(";")
    if len(body) < 12:
        return None
    try:
        return [int(body[i + 2 : i + 4] + body[i : i + 2], 16) for i in (0, 4, 8)]
    except ValueError:
        return None


class ToyNotConnectedError(Exception):
    """A command needs a live connection."""


class ProgramsFullError(Exception):
    """Every program slot on the toy is taken."""


class Toy:
    """A configured toy and its (optional) live BLE link."""

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        address: str,
        brand: str,
        model_key: str | None,
        adv_name: str | None,
        max_level: int = DEFAULT_MAX_LEVEL,
    ) -> None:
        self.hass = hass
        self.address = address
        self.brand = brand
        self.model_key = model_key
        self.adv_name = adv_name
        self.max_level = max_level
        self.protocol = catalog.create_protocol(brand, model_key)
        self.definition: dict[str, Any] = self.protocol.definition
        self.model_name = catalog.model_name(brand, model_key, adv_name)
        self.firmware: int | None = None
        self.battery: int | None = None
        #: what the toy keeps itself (lights, colour, heating) as it last reported
        #: it (key -> value); a key is missing until the toy has answered
        self.settings: dict[str, Any] = {}

        #: programs stored on the toy (indexes); None until the toy has answered
        self.programs: list[int] | None = None
        #: the toy keeps programs (remembered across restarts by the entry)
        self.programs_supported = False
        #: called when the toy turns out to keep programs (or not)
        self.on_programs: Callable[[bool], None] | None = None
        self._program_lock = asyncio.Lock()

        #: called after a successful identification: (model_key, firmware)
        self.on_identified: Callable[[str | None, int | None], None] | None = None

        self.connected = False
        self._link: ToyLink | None = None
        self._generation = 0
        self._closed = False
        self._failures = 0
        self._next_attempt = 0.0
        #: when the last attempt started or the link dropped (time.monotonic)
        self._last_try = 0.0
        self._connect_task: asyncio.Task[None] | None = None
        self._retry_unsub: CALLBACK_TYPE | None = None
        self._adv_unsub: CALLBACK_TYPE | None = None
        self._session_tasks: set[asyncio.Task[Any]] = set()
        self._slots_issue = False
        self.source: str | None = None
        self.last_error: str | None = None
        self.history: History = deque(maxlen=50)

        self._listeners: list[Callable[[], None]] = []
        self._link_lost_listeners: list[Callable[[], None]] = []

        # outputs
        self.power_scale = 1.0
        #: smallest non-zero output (0..0.5 of the range): motors do not start,
        #: and skin does not feel, below a threshold (see _final_value)
        self.start_level = DEFAULT_START_LEVEL
        self._sent_at: dict[OutputKey, float] = {}
        self._requested: dict[OutputKey, float] = {}
        self._desired: dict[OutputKey, int] = {}
        self._sent: dict[OutputKey, int] = {}
        self._last_flush = 0.0
        self._last_activity = 0.0
        self._flush_task: asyncio.Task[None] | None = None

        # stroker linear movement (port of the Rust update_linear_movement)
        self.position_time_s = 0.0
        self.requested_position = 0.0
        self._position_goal = 0
        self._position_current = 0
        self._position_duration_ms = 0

    # -- listeners ------------------------------------------------------------

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        """Called on any state change (connection, battery, levels)."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @callback
    def async_add_link_lost_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        """Called when a live link drops (before state listeners)."""
        self._link_lost_listeners.append(listener)
        return lambda: self._link_lost_listeners.remove(listener)

    @callback
    def async_notify(self) -> None:
        for listener in list(self._listeners):
            listener()

    # -- capabilities -----------------------------------------------------------

    @property
    def outputs(self) -> list[dict[str, Any]]:
        return list(self.definition.get("outputs", []))

    @property
    def level_outputs(self) -> list[dict[str, Any]]:
        """Outputs controlled by a level (everything except stroker position)."""
        return [output for output in self.outputs if output["type"] != POSITION_TYPE]

    @property
    def supports_position(self) -> bool:
        return self.protocol.supports_linear_movement() and any(
            output["type"] == POSITION_TYPE for output in self.outputs
        )

    @property
    def has_battery(self) -> bool:
        return self.protocol.battery_request() is not None

    @property
    def can_power_off(self) -> bool:
        return self.protocol.power_off_command() is not None

    def output_range(self, output_type: str, index: int) -> tuple[int, int]:
        for output in self.outputs:
            if output["type"] == output_type and int(output["index"]) == index:
                low, high = output.get("range") or (0, 20)
                return int(low), int(high)
        return 0, 0

    def user_range(self, output_type: str, index: int) -> tuple[int, int]:
        """Output range after the user's max-level cap.

        The cap is a share of each output's own range (10 of 20 = half of
        the air pump's 0-3 or a We-Vibe's 0-15), never below one step.
        """
        low, high = self.output_range(output_type, index)
        if output_type not in _CAPPED_TYPES or self.max_level >= MAX_LEVEL_SCALE:
            return low, high
        share = max(0, self.max_level) / MAX_LEVEL_SCALE

        def cap(bound: int) -> int:
            if bound == 0 or share == 0:
                return 0
            capped = max(1, round(abs(bound) * share))
            return capped if bound > 0 else -capped

        return cap(low), cap(high)

    def requested_level(self, output_type: str, index: int) -> float:
        return self._requested.get((output_type, index), 0.0)

    # -- lifecycle --------------------------------------------------------------

    @callback
    def async_start(self) -> None:
        """Watch advertisements and connect whenever the toy shows up."""
        self._adv_unsub = bluetooth.async_register_callback(
            self.hass,
            self._async_on_advertisement,
            bluetooth.BluetoothCallbackMatcher(address=self.address, connectable=True),
            bluetooth.BluetoothScanningMode.ACTIVE,
        )
        if bluetooth.async_address_present(self.hass, self.address, connectable=True):
            self._async_start_connect()

    async def async_stop(self) -> None:
        """Stop outputs, drop the link and cancel everything."""
        self._closed = True
        if self._adv_unsub is not None:
            self._adv_unsub()
            self._adv_unsub = None
        self._cancel_retry()
        if self._connect_task is not None:
            self._connect_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._connect_task
        link = self._link
        if link is not None and self.connected:
            with contextlib.suppress(BleakError, TimeoutError, ButtplugProtocolError):
                async with asyncio.timeout(3):
                    for command in self.protocol.stop_all():
                        await link.async_write(command)
        self._drop_link()
        if link is not None:
            await link.async_close()
        if self._slots_issue:
            ir.async_delete_issue(self.hass, DOMAIN, self._slots_issue_id)

    @callback
    def _async_on_advertisement(
        self,
        service_info: bluetooth.BluetoothServiceInfoBleak,
        change: bluetooth.BluetoothChange,
    ) -> None:
        if time.monotonic() >= self._next_attempt:
            self._async_start_connect()

    @callback
    def async_kick(self) -> None:
        """Try to connect now (e.g. user pressed reconnect)."""
        self._failures = 0
        self._next_attempt = 0.0
        self._async_start_connect()

    @callback
    def _async_start_connect(self) -> None:
        if self._closed or self.connected:
            return
        if self._connect_task is not None and not self._connect_task.done():
            return
        self._cancel_retry()
        self._connect_task = self.hass.async_create_background_task(
            self._async_connect(), f"{DOMAIN} connect {self.address}"
        )

    @callback
    def _cancel_retry(self) -> None:
        if self._retry_unsub is not None:
            self._retry_unsub()
            self._retry_unsub = None

    def _advertised_since(self, moment: float) -> bool:
        """Whether HA has heard the toy advertise after ``moment``."""
        info = bluetooth.async_last_service_info(self.hass, self.address, connectable=True)
        return info is not None and info.time > moment

    @callback
    def _async_schedule_retry(self, delay: float | None = None) -> None:
        if delay is None:
            delay = RECONNECT_BACKOFF[min(self._failures, len(RECONNECT_BACKOFF) - 1)]
            self._next_attempt = time.monotonic() + delay
        self._cancel_retry()

        @callback
        def _retry(_now: Any) -> None:
            self._retry_unsub = None
            if self._closed or self.connected:
                return
            if not bluetooth.async_address_present(self.hass, self.address, connectable=True):
                return  # gone for HA; its next advertisement calls us back
            if self._advertised_since(self._last_try):
                self._async_start_connect()
            else:  # still in HA's memory but silent: keep looking
                self._async_schedule_retry(ADVERT_POLL)

        self._retry_unsub = async_call_later(self.hass, max(delay, 0.01), _retry)

    async def _async_connect(self) -> None:
        if not bluetooth.async_address_present(self.hass, self.address, connectable=True):
            return  # its next advertisement calls us back
        self._last_try = time.monotonic()
        self._generation += 1
        generation = self._generation
        link: ToyLink | None = None
        try:
            async with asyncio.timeout(CONNECT_TIMEOUT):
                link = await async_open_link(
                    self.hass,
                    self.address,
                    self.model_name,
                    self.protocol,
                    lambda client: self._on_ble_disconnected(generation, client),
                    self.history,
                )
                await self._async_handshake(link)
                if not link.client.is_connected:
                    raise BleakError("link lost during the handshake")
        except asyncio.CancelledError:
            if link is not None:
                await link.async_close()
            raise
        except Exception as err:  # every failure must lead to a retry
            if link is not None:
                await link.async_close()
            if not isinstance(err, (BleakError, TimeoutError, ButtplugProtocolError)):
                _LOGGER.exception("%s: unexpected error while connecting", self.address)
            self._failures += 1
            self.last_error = f"{type(err).__name__}: {err}"
            self._handle_slot_error(err)
            _LOGGER.debug("%s: connect attempt %d failed: %s", self.address, self._failures, err)
            if not self._closed:
                self._async_schedule_retry()
            self.async_notify()
            return

        link.listener = self._async_on_unsolicited
        self._link = link
        self.connected = True
        self._failures = 0
        self._next_attempt = 0.0
        self.last_error = None
        self._clear_slot_issue()
        service_info = bluetooth.async_last_service_info(self.hass, self.address, connectable=True)
        self.source = service_info.source if service_info else None
        self._last_activity = time.monotonic()
        self._start_session_task(self._async_maintenance(link), "maintenance")
        if self.supports_position:
            self._start_session_task(self._async_movement(link), "movement")
        _LOGGER.info(
            "%s: connected (%s, fw %s) via %s",
            self.address,
            self.model_name,
            self.firmware,
            self.source,
        )
        async_dispatcher_send(self.hass, SIGNAL_TOY_CONNECTION, self)
        self.async_notify()

    async def _async_handshake(self, link: ToyLink) -> None:
        """Initialize, identify and bring every output to a known (off) state."""
        for command in self.protocol.initialize_commands():
            await link.async_write(command)
        request = self.protocol.identify_request()
        if request is not None:
            for _attempt in range(IDENTIFY_ATTEMPTS):
                reply = await link.async_request(request, IDENTIFY_TIMEOUT)
                if reply is None:
                    continue
                model_key, firmware, _mac = self.protocol.parse_identify_reply(reply)
                if model_key is not None:
                    self.firmware = firmware
                    if not catalog.is_known_model(self.brand, model_key):
                        _LOGGER.warning(
                            "%s reports the unknown model code %r (firmware %s); it works as "
                            "the brand default. Please open an issue so it can be added: "
                            "https://github.com/FLab-Projects/Lovense-WeVibe-Home-Assistant-"
                            "integration/issues/new?template=new_device.yml",
                            self.address,
                            model_key,
                            firmware,
                        )
                        model_key = None
                    if self.on_identified is not None:
                        self.on_identified(model_key, firmware)
                    break
            else:
                _LOGGER.warning(
                    "%s: no identification reply, using stored model %s",
                    self.address,
                    self.model_key,
                )
        for command in self.protocol.stop_all():
            await link.async_write(command)

    def _handle_slot_error(self, err: Exception) -> None:
        if not isinstance(err, BleakOutOfConnectionSlotsError) or self._slots_issue:
            return
        self._slots_issue = True
        _LOGGER.warning(
            "%s: no free Bluetooth connection slot on any adapter or proxy near "
            "the toy; free a slot or add another proxy",
            self.address,
        )
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self._slots_issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="no_connection_slots",
            translation_placeholders={"name": self.model_name, "address": self.address},
        )

    def _clear_slot_issue(self) -> None:
        if self._slots_issue:
            self._slots_issue = False
            ir.async_delete_issue(self.hass, DOMAIN, self._slots_issue_id)

    @property
    def _slots_issue_id(self) -> str:
        return f"no_connection_slots_{self.address}"

    # -- link loss ----------------------------------------------------------------

    def _on_ble_disconnected(self, generation: int, _client: BleakClient) -> None:
        """Bleak callback; may arrive from another thread."""
        self.hass.loop.call_soon_threadsafe(self._async_link_lost, generation)

    @callback
    def _async_link_lost(self, generation: int) -> None:
        if generation != self._generation or not self.connected:
            return
        _LOGGER.info("%s: disconnected", self.address)
        self._drop_link()
        for listener in list(self._link_lost_listeners):
            listener()
        async_dispatcher_send(self.hass, SIGNAL_TOY_CONNECTION, self)
        self.async_notify()
        if not self._closed:
            # a glitch: the toy advertises again at once; switched off: it
            # stays silent and costs nothing until it is back
            self._failures = 0
            self._next_attempt = 0.0
            self._last_try = time.monotonic()
            self._async_schedule_retry(0.0)

    @callback
    def _drop_link(self) -> None:
        """Forget the link and every piece of state bound to it."""
        self.connected = False
        self._link = None
        for task in list(self._session_tasks):
            task.cancel()
        self._session_tasks.clear()
        if self._flush_task is not None:
            self._flush_task.cancel()
            self._flush_task = None
        self._requested.clear()
        self._desired.clear()
        self._sent.clear()
        self.requested_position = 0.0
        self._position_goal = self._position_current
        self._position_duration_ms = 0

    def _start_session_task(self, coro: Coroutine[Any, Any, None], name: str) -> asyncio.Task[None]:
        task = self.hass.async_create_background_task(coro, f"{DOMAIN} {name} {self.address}")
        self._session_tasks.add(task)
        task.add_done_callback(self._session_tasks.discard)
        return task

    async def _async_force_disconnect(self, link: ToyLink) -> None:
        generation = self._generation
        await link.async_close()
        self._async_link_lost(generation)

    # -- session tasks ------------------------------------------------------------

    async def _async_maintenance(self, link: ToyLink) -> None:
        """Battery polling and idle keepalive for one link."""
        battery_request = self.protocol.battery_request()
        keepalive = self.protocol.keepalive_request()
        if battery_request is None and keepalive is None:
            return
        failures = 0
        zeros = 0
        next_battery = time.monotonic()
        await self._async_read_settings(link)
        await self._async_read_program_list(link)
        while True:
            now = time.monotonic()
            reply: str | None
            if battery_request is not None and now >= next_battery:
                next_battery = now + BATTERY_INTERVAL
                reply = await self._async_safe_request(link, battery_request)
                level = None if reply is None else self.protocol.parse_battery(reply)
                if level is None:
                    # no answer, or one we could not read: ask again soon,
                    # not in a minute — the sensor must not stay empty
                    next_battery = now + (BATTERY_RETRY if reply is not None else 3 * BATTERY_RETRY)
                elif level == 0 and zeros < BATTERY_ZERO_CHECKS:
                    # a toy that answers is not empty: some report 0 right
                    # after waking up, so a 0 is believed only when it repeats
                    zeros += 1
                    next_battery = now + BATTERY_RETRY
                    _LOGGER.debug("%s: battery reads 0, asking again", self.address)
                else:
                    zeros = 0
                    if level != self.battery:
                        self.battery = level
                        self.async_notify()
            elif keepalive is not None and now - self._last_activity >= PING_INTERVAL:
                reply = await self._async_safe_request(link, keepalive)
            else:
                await asyncio.sleep(min(PING_INTERVAL, max(1.0, next_battery - now)))
                continue
            if reply is None:
                failures += 1
                _LOGGER.debug("%s: missed reply %d", self.address, failures)
                if failures >= PING_MAX_FAILURES:
                    _LOGGER.info("%s: unresponsive, reconnecting", self.address)
                    await self._async_force_disconnect(link)
                    return
            else:
                failures = 0
                self._last_activity = time.monotonic()

    async def _async_read_settings(self, link: ToyLink) -> None:
        """Ask the toy how it is set up (it keeps this across power cycles)."""
        changed = False
        for key, setting in self.protocol.settings().items():
            reply = await self._async_safe_request(link, setting.read)
            value = None if reply is None else setting.parse(reply)
            if value is not None:
                self.settings[key] = value
                changed = True
        if changed:
            self.async_notify()

    # -- programs on the toy --------------------------------------------------------

    async def _async_read_program_list(self, link: ToyLink) -> list[int] | None:
        store = self.protocol.programs()
        if store is None:
            return None
        reply = await self._async_safe_request(link, store.list_request(), IDENTIFY_TIMEOUT)
        programs = None if reply is None else store.parse_list(reply)
        supported = programs is not None
        if supported or reply is not None:  # silence proves nothing
            if supported != self.programs_supported and self.on_programs is not None:
                self.on_programs(supported)
            self.programs_supported = supported
        self.programs = programs
        self.async_notify()
        return programs

    async def async_programs(self) -> list[dict[str, Any]]:
        """Every program on the toy with its digits (one per PROGRAM_STEP_MS)."""
        store = self.protocol.programs()
        if store is None:
            raise ButtplugProtocolError(f"{self.model_name} keeps no programs")
        async with self._program_lock:
            link = self.require_link()
            indexes = await self._async_read_program_list(link)
            if indexes is None:
                raise ButtplugProtocolError(f"{self.model_name} did not list its programs")
            programs = []
            for index in indexes:
                parts: dict[int, str] = {}

                def complete(replies: list[str], index: int = index, parts: dict = parts) -> bool:
                    part, total, digits = store.parse_part(index, replies[-1]) or (0, 0, "")
                    parts[part] = digits
                    return len(parts) >= total

                await link.async_request_all(store.read_request(index), complete, REQUEST_TIMEOUT)
                programs.append(
                    {"index": index, "digits": "".join(parts[key] for key in sorted(parts))}
                )
            return programs

    async def async_program_upload(
        self, digits: str, progress: Callable[[int, int], None] | None = None
    ) -> int:
        """Store a program on the toy in its first free slot; returns the slot."""
        store = self.protocol.programs()
        if store is None:
            raise ButtplugProtocolError(f"{self.model_name} keeps no programs")
        async with self._program_lock:
            link = self.require_link()
            indexes = await self._async_read_program_list(link)
            if indexes is None:
                raise ButtplugProtocolError(f"{self.model_name} did not list its programs")
            slot = next((i for i in range(store.slots) if i not in indexes), None)
            if slot is None:
                raise ProgramsFullError(self.model_name)
            commands = store.upload_commands(slot, digits)
            for number, command in enumerate(commands, start=1):
                if number < len(commands):
                    await link.async_write(command)
                    if progress is not None:
                        progress(number, len(commands))
                    # the toy writes each piece to its memory: give it the time
                    # Lovense Remote gives it
                    await asyncio.sleep(PROGRAM_CHUNK_INTERVAL)
                    continue
                reply = await link.async_request(
                    Request(command, store.upload_done), REQUEST_TIMEOUT
                )
                if reply is None:
                    raise ButtplugProtocolError("the toy did not confirm the program")
            if progress is not None:
                progress(len(commands), len(commands))
            await self._async_read_program_list(link)
            return slot

    async def async_program_remove(self, index: int) -> None:
        store = self.protocol.programs()
        if store is None:
            raise ButtplugProtocolError(f"{self.model_name} keeps no programs")
        async with self._program_lock:
            link = self.require_link()
            if await link.async_request(store.remove_request(index), REQUEST_TIMEOUT) is None:
                raise ButtplugProtocolError("the toy did not confirm the removal")
            await self._async_read_program_list(link)

    @callback
    def _async_on_unsolicited(self, reply: str) -> None:
        """A reply nobody asked for: some toys report a setting change on their own."""
        for key, setting in self.protocol.settings().items():
            value = setting.parse(reply)
            if value is not None:
                if self.settings.get(key) != value:
                    self.settings[key] = value
                    self.async_notify()
                return
        _LOGGER.debug("%s: unsolicited reply ignored: %r", self.address, reply)

    async def async_diagnostic_replies(self) -> dict[str, str | None]:
        """Raw answers to the protocol's read-only questions (for diagnostics)."""
        link = self._link
        if link is None or not self.connected:
            return {}
        replies: dict[str, str | None] = {}
        for command in self.protocol.diagnostic_queries():
            request = Request(command, lambda _reply: True)
            replies[command.decode(errors="replace")] = await self._async_safe_request(
                link, request, IDENTIFY_TIMEOUT
            )
        return replies

    async def async_set_setting(self, key: str, value: Any) -> None:
        """Change something the toy keeps itself (a light, its colour, heating)."""
        setting = self.protocol.settings().get(key)
        if setting is None:
            raise ButtplugProtocolError(f"{self.model_name} has no {key} setting")
        if setting.options and value not in setting.options:
            raise ButtplugProtocolError(f"{value!r} is not one of {setting.options}")
        link = self.require_link()
        await link.async_write(setting.command(value))
        self.settings[key] = value
        self.async_notify()

    async def _async_safe_request(
        self, link: ToyLink, request: Any, timeout: float | None = None
    ) -> str | None:
        try:
            return await link.async_request(request, timeout or REQUEST_TIMEOUT)
        except BleakError as err:
            _LOGGER.debug("%s: request failed: %s", self.address, err)
            return None

    async def _async_movement(self, link: ToyLink) -> None:
        """Drive FSetSite steps toward the goal (port of update_linear_movement)."""
        last_goal = self._position_goal
        move_amount = 0
        while True:
            goal = self._position_goal
            if goal != last_goal:
                last_goal = goal
                # Move every 100ms, in that many chunks (Rust: duration/100, min 1).
                steps = max(1, self._position_duration_ms // 100)
                distance = goal - self._position_current
                move_amount = int(distance / steps)
                if move_amount == 0:
                    move_amount = (distance > 0) - (distance < 0)
            if self._position_current != last_goal and move_amount:
                current = self._position_current + move_amount
                current = max(current, last_goal) if move_amount < 0 else min(current, last_goal)
                self._position_current = current
                await link.async_write(self.protocol.position_step_command(current))
                self._last_activity = time.monotonic()
            await asyncio.sleep(MOVEMENT_TICK)

    # -- output control ------------------------------------------------------------

    async def async_probe_motion(self, seconds: float) -> dict[str, Any]:
        """Ask a Lovense toy for its motion stream for a while (experimental).

        Max and Nora are documented to stream accelerometer readings after
        ``StartMove:1;`` as ``G`` + three little-endian 16-bit hex words; this
        reports what the toy really sends, to learn which toys have a sensor.
        """
        link = self.require_link()
        replies: list[str] = []
        previous, link.listener = link.listener, replies.append
        try:
            await link.async_write(b"StartMove:1;")
            await asyncio.sleep(seconds)
            await link.async_write(b"StopMove:1;")
            await asyncio.sleep(0.3)
        finally:
            link.listener = previous
        motion = [reply for reply in replies if reply.startswith("G")]
        return {
            "model": self.model_name,
            "seconds": seconds,
            "replies": len(replies),
            "motion_readings": len(motion),
            "readings_per_second": round(len(motion) / seconds, 1),
            "samples": [{"raw": raw, "xyz": parse_motion(raw)} for raw in motion[:5]],
            "other_replies": sorted({reply for reply in replies if not reply.startswith("G")})[:10],
        }

    def require_link(self) -> ToyLink:
        if not self.connected or self._link is None:
            raise ToyNotConnectedError(self.address)
        return self._link

    def _final_value(self, output_type: str, index: int, value: float) -> int:
        """Apply user cap, power scale and the perceptual curve to a level.

        Perception of vibration grows roughly in proportion to its strength
        (Stevens' power law, exponent near 1 for low-frequency vibration)
        but only above a detection threshold, and toy motors do not start
        below a minimum level either. So a level is mapped as

            0 -> 0,   x > 0 -> start + (1 - start) * x

        on the capped range, after the power scale: every non-zero value —
        a quiet pattern, a low volume — is something you can feel, and the
        steps above it stay even.
        """
        low, high = self.user_range(output_type, index)
        value = max(low, min(high, value))
        if output_type not in _CAPPED_TYPES:
            return round(value)
        bound = high if value >= 0 else low
        if bound == 0:
            return 0
        share = abs(value) / abs(bound) * self.power_scale
        if share < 0.005:
            return 0
        share = self.start_level + (1 - self.start_level) * min(1.0, share)
        steps = max(1, round(share * abs(bound)))
        return steps if value >= 0 else -steps

    @callback
    def async_set_level(self, output_type: str, index: int, value: float) -> None:
        """User/client level for one output (sliders, services, Buttplug)."""
        self.require_link()
        low, high = self.user_range(output_type, index)
        self._requested[(output_type, index)] = float(max(low, min(high, value)))
        self.async_apply_output(output_type, index, value)
        self.async_notify()

    @callback
    def async_apply_output(self, output_type: str, index: int, value: float) -> None:
        """Drive an output without touching the requested level (patterns)."""
        if not self.connected:
            return
        final = self._final_value(output_type, index, value)
        if output_type == "oscillate" and final == 0 and self.protocol.supports_linear_movement():
            self._hold_position()
        self._desired[(output_type, index)] = final
        if self._flush_task is None or self._flush_task.done():
            self._flush_task = self._start_session_task(self._async_flush(), "flush")

    @callback
    def async_reapply_levels(self) -> None:
        """Re-send requested levels (after a power-scale change)."""
        for (output_type, index), value in self._requested.items():
            self.async_apply_output(output_type, index, value)

    async def _async_flush(self) -> None:
        """Send pending output changes, at most every MIN_WRITE_INTERVAL."""
        while self.connected and self._link is not None:
            now = time.monotonic()
            changed = [
                (key, value) for key, value in self._desired.items() if self._sent.get(key) != value
            ]
            pending = [(key, value) for key, value in changed if self._due(key, value, now) <= 0]
            if not pending:
                if not changed:
                    return
                # only slow outputs (the air pump) are waiting for their turn;
                # wake up often enough for other outputs set in the meantime
                due = min(self._due(key, value, now) for key, value in changed)
                await asyncio.sleep(min(due, MIN_WRITE_INTERVAL))
                continue
            wait = MIN_WRITE_INTERVAL - (now - self._last_flush)
            if wait > 0:
                await asyncio.sleep(wait)
                continue  # re-read: newer values replace older ones
            link = self._link
            changes = [(key[0], key[1], value) for key, value in pending]
            try:
                commands = self.protocol.encode_outputs(changes)
            except ButtplugProtocolError as err:
                _LOGGER.warning("%s: %s", self.address, err)
                for key, _value in pending:
                    self._desired.pop(key, None)
                continue
            self._last_flush = time.monotonic()
            self._last_activity = self._last_flush
            try:
                for command in commands:
                    await link.async_write(command)
            except BleakError as err:
                _LOGGER.debug("%s: write failed: %s", self.address, err)
                return
            for key, value in pending:
                self._sent[key] = value
                self._sent_at[key] = self._last_flush

    def _due(self, key: OutputKey, value: int, now: float) -> float:
        """Seconds until a slow output may change again (0: now)."""
        interval = SLOW_OUTPUT_INTERVAL.get(key[0])
        if interval is None or value == 0 or key not in self._sent_at:
            return 0.0
        return max(0.0, self._sent_at[key] + interval - now)

    @callback
    def async_set_start_level(self, share: float) -> None:
        self.start_level = min(0.5, max(0.0, float(share)))
        self.async_reapply_levels()
        self.async_notify()

    async def async_stop_all(self) -> None:
        """Stop every output now (bypasses the coalescing scheduler)."""
        self._requested.clear()
        self.requested_position = float(self._position_current)
        self._hold_position()
        link = self._link
        if self.connected and link is not None:
            if self._flush_task is not None:
                self._flush_task.cancel()
                self._flush_task = None
            for output in self.level_outputs:
                key = (output["type"], int(output["index"]))
                self._desired[key] = 0
                self._sent[key] = 0
            try:
                for command in self.protocol.stop_all():
                    await link.async_write(command)
                # a panic leaves nothing warming up either
                for key, setting in self.protocol.settings().items():
                    if setting.off_on_stop and self.settings.get(key) is not False:
                        await link.async_write(setting.command(False))
                        self.settings[key] = False
            except BleakError as err:
                _LOGGER.debug("%s: stop failed: %s", self.address, err)
        self.async_notify()

    async def async_power_off(self) -> None:
        """Ask the toy to switch itself off; it drops the link on its own."""
        command = self.protocol.power_off_command()
        if command is None:
            return
        link = self.require_link()
        self._requested.clear()
        await link.async_write(command)
        self.async_notify()

    # -- stroker position ----------------------------------------------------------

    def _hold_position(self) -> None:
        self._position_duration_ms = 0
        self._position_goal = self._position_current

    @callback
    def async_set_position(self, position: float, duration_ms: int | None = None) -> None:
        """Move a stroker to a 0-100 position."""
        self.require_link()
        if not self.supports_position:
            raise ButtplugProtocolError(f"{self.model_name} has no linear position")
        if duration_ms is None:
            duration_ms = int(self.position_time_s * 1000)
        self.requested_position = float(max(0, min(100, position)))
        self._position_duration_ms = max(0, int(duration_ms))
        self._position_goal = int(self.requested_position)
        self.async_notify()

    # -- power scale -----------------------------------------------------------------

    @callback
    def async_set_power_scale(self, scale: float) -> None:
        self.power_scale = min(1.0, max(0.0, float(scale)))
        self.async_reapply_levels()
        self.async_notify()


async def async_probe(
    hass: HomeAssistant, address: str, brand: str, adv_name: str | None
) -> tuple[str | None, int | None]:
    """Connect once, identify the model and disconnect (config flow).

    Returns (model_key, firmware). Raises BleakError/TimeoutError when the toy
    cannot be reached or has no known UART service.
    """
    protocol = catalog.create_protocol(brand, None)
    history: History = deque(maxlen=10)
    async with asyncio.timeout(CONNECT_TIMEOUT):
        link = await async_open_link(
            hass, address, adv_name or address, protocol, lambda _client: None, history
        )
        try:
            for command in protocol.initialize_commands():
                await link.async_write(command)
            request = protocol.identify_request()
            if request is not None:
                for _attempt in range(IDENTIFY_ATTEMPTS):
                    reply = await link.async_request(request, IDENTIFY_TIMEOUT)
                    if reply is None:
                        continue
                    model_key, firmware, _mac = protocol.parse_identify_reply(reply)
                    if model_key is not None:
                        if catalog.is_known_model(brand, model_key):
                            return model_key, firmware
                        _LOGGER.warning(
                            "%s: unknown %s model %r, using generic controls; please report it",
                            address,
                            brand,
                            model_key,
                        )
                        return None, firmware
            model_key = protocol.identify_fallback(adv_name)
            return (model_key if catalog.is_known_model(brand, model_key) else None), None
        finally:
            await link.async_close()
