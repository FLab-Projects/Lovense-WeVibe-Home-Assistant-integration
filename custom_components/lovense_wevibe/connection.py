"""One live GATT session with a toy.

Owns the Bleak client, the UART characteristics, notification parsing and the
two kinds of traffic:

- writes (fire-and-forget or GATT-acked): serialized by a short write lock
  that is held only while a single packet is being written;
- requests (a write plus a matching notification reply): serialized among
  themselves, but never block plain writes while a reply is awaited.

Connections go through Home Assistant's Bluetooth stack, so local adapters
and ESPHome Bluetooth proxies work alike: HA routes every attempt through the
best scanner that currently has a free connection slot.
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable
import contextlib
from datetime import datetime
import logging
from typing import Any

from bleak import BleakClient
from bleak.backends.characteristic import BleakGATTCharacteristic
from bleak.backends.service import BleakGATTServiceCollection
from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection
from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant

from .lovense import LovenseResponseAccumulator
from .protocols import ButtplugProtocol, Request

_LOGGER = logging.getLogger(__name__)

#: connection attempts per establish_connection call (each may use another proxy)
CONNECT_ATTEMPTS = 3
#: a reply still without its ';' after this long is taken as complete (seconds)
UNTERMINATED_REPLY_WAIT = 0.25

History = deque[tuple[str, str, str]]


class ToyNotFoundError(BleakError):
    """No connectable scanner currently sees the toy."""


class CharacteristicsNotFoundError(BleakError):
    """The device has no UART service this brand knows about."""


def resolve_characteristics(
    services: BleakGATTServiceCollection, protocol: ButtplugProtocol
) -> tuple[str, BleakGATTCharacteristic, BleakGATTCharacteristic | None] | None:
    """Find (service_uuid, tx, rx) for the brand's UART service."""
    # 1) static table
    for service_uuid, chars in protocol.service_candidates().items():
        service = services.get_service(service_uuid)
        if service is None:
            continue
        tx_char = service.get_characteristic(chars["tx"])
        if tx_char is not None:
            return service_uuid, tx_char, service.get_characteristic(chars["rx"])

    # 2) dynamic UUID families (Lovense 3rd generation)
    for service in services:
        chars = protocol.dynamic_tx_rx(service.uuid)
        if chars is None:
            continue
        tx_char = service.get_characteristic(chars["tx"])
        if tx_char is not None:
            return service.uuid, tx_char, service.get_characteristic(chars["rx"])

    # 3) single-characteristic UARTs: service and characteristic share a UUID
    known = set(protocol.service_candidates())
    for service in services:
        if service.uuid not in known and protocol.dynamic_tx_rx(service.uuid) is None:
            continue
        char = service.get_characteristic(service.uuid)
        if char is not None:
            return service.uuid, char, char
    return None


def _payload_repr(data: bytes) -> str:
    try:
        return repr(data.decode("ascii"))
    except UnicodeDecodeError:
        return data.hex()


class ToyLink:
    """An established GATT session."""

    def __init__(
        self,
        client: BleakClient,
        service_uuid: str,
        tx_char: BleakGATTCharacteristic,
        rx_char: BleakGATTCharacteristic | None,
        write_ack: bool,
        history: History,
    ) -> None:
        self.client = client
        self.service_uuid = service_uuid
        self._tx = tx_char
        self._rx = rx_char
        self.write_ack = write_ack
        self._history = history
        self._accumulator = LovenseResponseAccumulator()
        self._flush_handle: asyncio.TimerHandle | None = None
        self._write_lock = asyncio.Lock()
        self._request_lock = asyncio.Lock()
        self._waiter: tuple[Callable[[str], bool], asyncio.Future[str]] | None = None
        #: a request answered in several replies: (accepts, take)
        self._collector: tuple[Callable[[str], bool], Callable[[str], None]] | None = None
        #: gets replies no request asked for (sensor streams); None ignores them
        self.listener: Callable[[str], None] | None = None

    async def async_start_notify(self) -> None:
        if self._rx is not None:
            await self.client.start_notify(self._rx, self._on_notification)

    def _record(self, direction: str, payload: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self._history.append((stamp, direction, payload))

    def _on_notification(self, _char: Any, data: bytearray) -> None:
        if self._flush_handle is not None:
            self._flush_handle.cancel()
            self._flush_handle = None
        for reply in self._accumulator.feed(bytes(data)):
            self._deliver(reply)
        if self._accumulator.pending:
            # the rest of a long reply follows within milliseconds; a reply
            # that never gets its ';' is taken as it is once the toy is quiet
            self._flush_handle = asyncio.get_running_loop().call_later(
                UNTERMINATED_REPLY_WAIT, self._flush
            )

    def _flush(self) -> None:
        self._flush_handle = None
        if (reply := self._accumulator.flush()) is not None:
            self._deliver(reply)

    def _deliver(self, reply: str) -> None:
        self._record("rx", reply)
        collector = self._collector
        if collector is not None and collector[0](reply):
            collector[1](reply)
            return
        waiter = self._waiter
        if waiter is not None and not waiter[1].done() and waiter[0](reply):
            waiter[1].set_result(reply)
        elif self.listener is not None:
            self.listener(reply)
        else:
            _LOGGER.debug("unsolicited reply ignored: %r", reply)

    async def async_write(self, data: bytes) -> None:
        """Write one packet."""
        async with self._write_lock:
            await self.client.write_gatt_char(self._tx, data, response=self.write_ack)
        self._record("tx", _payload_repr(data))

    async def async_request(self, request: Request, timeout: float) -> str | None:
        """Write a command and wait for its reply; None on timeout."""
        async with self._request_lock:
            future: asyncio.Future[str] = asyncio.get_running_loop().create_future()
            self._waiter = (request.accepts, future)
            try:
                await self.async_write(request.command)
                async with asyncio.timeout(timeout):
                    return await future
            except TimeoutError:
                return None
            finally:
                self._waiter = None

    async def async_request_all(
        self, request: Request, complete: Callable[[list[str]], bool], timeout: float
    ) -> list[str]:
        """Write a command whose answer comes in several replies; collect them
        until ``complete`` says so (or the timeout, returning what came)."""
        async with self._request_lock:
            replies: list[str] = []
            done: asyncio.Future[None] = asyncio.get_running_loop().create_future()

            def take(reply: str) -> None:
                replies.append(reply)
                if not done.done() and complete(replies):
                    done.set_result(None)

            self._collector = (request.accepts, take)
            try:
                await self.async_write(request.command)
                async with asyncio.timeout(timeout):
                    await done
            except TimeoutError:
                pass
            finally:
                self._collector = None
            return replies

    async def async_close(self) -> None:
        if self._flush_handle is not None:
            self._flush_handle.cancel()
            self._flush_handle = None
        with contextlib.suppress(BleakError, TimeoutError, EOFError):
            await self.client.disconnect()


async def async_open_link(
    hass: HomeAssistant,
    address: str,
    name: str,
    protocol: ButtplugProtocol,
    disconnected_callback: Callable[[BleakClient], None],
    history: History,
) -> ToyLink:
    """Connect, resolve the UART and subscribe to replies."""
    ble_device = bluetooth.async_ble_device_from_address(hass, address, connectable=True)
    if ble_device is None:
        raise ToyNotFoundError(f"{address} is not reachable by any connectable scanner")

    def _latest_ble_device() -> Any:
        # retries re-pick the best scanner instead of the one that just failed
        return (
            bluetooth.async_ble_device_from_address(hass, address, connectable=True) or ble_device
        )

    client = await establish_connection(
        BleakClientWithServiceCache,
        ble_device,
        name,
        disconnected_callback=disconnected_callback,
        ble_device_callback=_latest_ble_device,
        max_attempts=CONNECT_ATTEMPTS,
    )
    try:
        resolved = resolve_characteristics(client.services, protocol)
        if resolved is None:
            # The service cache may be stale (firmware update): drop it so the
            # next attempt runs a fresh discovery.
            await client.clear_cache()
            uuids = [service.uuid for service in client.services]
            raise CharacteristicsNotFoundError(
                f"{address}: no {protocol.brand} UART service among {uuids}"
            )
        service_uuid, tx_char, rx_char = resolved
        write_ack = protocol.write_ack_mode or ("write-without-response" not in tx_char.properties)
        link = ToyLink(client, service_uuid, tx_char, rx_char, write_ack, history)
        await link.async_start_notify()
    except BaseException:
        with contextlib.suppress(BleakError, TimeoutError, EOFError):
            await client.disconnect()
        raise
    return link
