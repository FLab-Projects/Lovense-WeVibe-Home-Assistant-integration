"""Fixtures: a fake Bluetooth radio and fake GATT clients.

Home Assistant itself is real (pytest-homeassistant-custom-component). Only
the radio is simulated: which addresses are "in range", the advertisement
callbacks the integration registers, and the GATT client returned by
bleak-retry-connector.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Generator
from dataclasses import dataclass, field, replace
import time
from typing import Any
from unittest.mock import patch

from bleak.backends.device import BLEDevice
from bleak.backends.scanner import AdvertisementData
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.lovense_wevibe import (
    pattern_player as pattern_player_module,
    toy as toy_module,
)
from custom_components.lovense_wevibe.const import (
    CONF_ADV_NAME,
    CONF_BRAND,
    CONF_ENTRY_TYPE,
    CONF_MODEL_KEY,
    DOMAIN,
    ENTRY_TYPE_TOY,
)

LOVENSE_ADDRESS = "AA:BB:CC:DD:EE:01"
WEVIBE_ADDRESS = "AA:BB:CC:DD:EE:02"

LOVENSE_SERVICE = "5a300001-0023-4bd4-bbd5-a6920e4c5653"
LOVENSE_TX = "5a300002-0023-4bd4-bbd5-a6920e4c5653"
LOVENSE_RX = "5a300003-0023-4bd4-bbd5-a6920e4c5653"
WEVIBE_SERVICE = "f000bb03-0451-4000-b000-000000000000"
WEVIBE_TX = "f000c000-0451-4000-b000-000000000000"
WEVIBE_RX = "f000b000-0451-4000-b000-000000000000"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load custom_components/ in every test."""


# -- fake GATT ----------------------------------------------------------------


@dataclass
class FakeChar:
    uuid: str
    properties: list[str]


@dataclass
class FakeService:
    uuid: str
    chars: dict[str, FakeChar]

    def get_characteristic(self, uuid: str) -> FakeChar | None:
        return self.chars.get(uuid)


class FakeServices:
    def __init__(self, services: list[FakeService]) -> None:
        self._services = services

    def get_service(self, uuid: str) -> FakeService | None:
        return next((s for s in self._services if s.uuid == uuid), None)

    def __iter__(self):
        return iter(self._services)


def lovense_services() -> FakeServices:
    return FakeServices(
        [
            FakeService(
                LOVENSE_SERVICE,
                {
                    LOVENSE_TX: FakeChar(LOVENSE_TX, ["write", "write-without-response"]),
                    LOVENSE_RX: FakeChar(LOVENSE_RX, ["notify"]),
                },
            )
        ]
    )


def wevibe_services() -> FakeServices:
    return FakeServices(
        [
            FakeService(
                WEVIBE_SERVICE,
                {
                    WEVIBE_TX: FakeChar(WEVIBE_TX, ["write"]),
                    WEVIBE_RX: FakeChar(WEVIBE_RX, ["notify"]),
                },
            )
        ]
    )


@dataclass
class ToyProfile:
    """How a fake toy behaves on the air."""

    name: str
    services: Callable[[], FakeServices]
    model_letter: str | None = None  # Lovense DeviceType answer
    battery: int = 85
    battery_first: list[int] = field(default_factory=list)  # readings before `battery`
    light: bool | None = True  # the indicator LED; None: the toy does not answer
    color: int | None = None  # Gemini's LED colour (1-3); None: not a colour toy
    heat: tuple[int, int] | None = None  # Spinel's HeatS:<state>:<on>; None: no heater
    burst_time: int | None = None  # Spinel's turbo length (s); None: no turbo
    programs: dict[int, str] | None = None  # programs kept by the toy; None: none
    replies: bool = True
    fail_connect: Exception | None = None
    motion: bool = False  # streams accelerometer readings after StartMove:1;


class FakeClient:
    """Stands in for BleakClientWithServiceCache."""

    def __init__(self, radio: FakeRadio, address: str, disconnected_callback: Any) -> None:
        self.radio = radio
        self.address = address
        self.profile = radio.profiles[address]
        self.services = self.profile.services()
        self._disconnected_callback = disconnected_callback
        self._notify: Callable[[Any, bytearray], None] | None = None
        self.connected = True
        self.writes: list[bytes] = []
        self.uploading = ""
        self.write_flags: list[bool] = []

    @property
    def is_connected(self) -> bool:
        return self.connected

    async def start_notify(self, char: Any, callback: Any) -> None:
        self._notify = callback

    async def write_gatt_char(self, char: Any, data: bytes, response: bool = False) -> None:
        if not self.connected:
            from bleak.exc import BleakError

            raise BleakError("not connected")
        self.writes.append(bytes(data))
        self.write_flags.append(response)
        if data == b"StartMove:1;" and self.profile.motion and self._notify is not None:
            loop = asyncio.get_running_loop()
            for step in range(3):
                packet = f"G{step:02X}008312ED00;".encode()
                loop.call_later(0.05 * (step + 1), self._notify, None, bytearray(packet))
        reply = self._reply(bytes(data))
        if reply is not None and self._notify is not None and self.profile.replies:
            notify = self._notify
            asyncio.get_running_loop().call_soon(notify, None, bytearray(reply))

    def _reply(self, data: bytes) -> bytes | None:
        if self.profile.model_letter is None:
            return None
        if data == b"DeviceType;":
            return f"{self.profile.model_letter}:11:0082059AD3BD;".encode()
        if data == b"Battery;":
            if self.profile.battery_first:
                return f"{self.profile.battery_first.pop(0)};".encode()
            return f"{self.profile.battery};".encode()
        if data == b"GetLight;" and self.profile.light is not None:
            return f"Light:{int(self.profile.light)};".encode()
        if data in (b"Light:on;", b"Light:off;"):
            self.profile.light = data == b"Light:on;"
        if data == b"GetColor;" and self.profile.color is not None:
            return f"GetColor:{self.profile.color};".encode()
        if data.startswith(b"SetColor:") and self.profile.color is not None:
            self.profile.color = int(data[9:-1])
        if self.profile.heat is not None:
            if data == b"HeatS;":
                return "HeatS:{}:{};".format(*self.profile.heat).encode()
            if data in (b"Heat:1;", b"Heat:0;"):  # answered with the new state
                self.profile.heat = (1, int(data == b"Heat:1;"))
                return "HeatS:{}:{};".format(*self.profile.heat).encode()
        if self.profile.programs is not None:
            reply = self._program_reply(data)
            if reply is not None:
                return reply or None  # b"": the toy says nothing
        if self.profile.burst_time is not None:
            if data == b"BurstMode;":
                return b"BurstMode:0:0;"
            if data == b"BurstMode:1;":
                return b"BurstMode:2:1"  # really sent without its ';'
            if data == b"BurstTime;":
                return f"BurstTime:{self.profile.burst_time};".encode()
            if data.startswith(b"BurstTime:"):
                self.profile.burst_time = int(data[10:-1])
        return b"OK;"

    def _program_reply(self, data: bytes) -> bytes | None:
        programs = self.profile.programs
        assert programs is not None
        text = data.decode()
        if text == "GetPatten;":
            return f"P:{''.join(str(i) for i in sorted(programs))};".encode()
        if text.startswith("GetPatten:"):
            index = int(text[10:-1])
            digits = programs[index]
            parts = [digits[i : i + 8] for i in range(0, len(digits), 8)] or [""]
            # a long program comes in several replies
            return "".join(
                f"P{index}:{n:02d}/{len(parts):02d}:{part};" for n, part in enumerate(parts, 1)
            ).encode()
        if text.startswith("Pl"):
            slot, rest = text[2:-1].split(":", 1)
            position, chunk = rest.split(":")
            part, total = map(int, position.split("/"))
            self.uploading = (self.uploading if part > 1 else "") + chunk
            if part == total:
                programs[int(slot)] = self.uploading
                return b"OK;"
            return b""
        if text.startswith("Remove:"):
            programs.pop(int(text[7:-1]), None)
            return b"2500b;"
        return None

    def push(self, packet: bytes) -> None:
        """The toy sends something on its own."""
        assert self._notify is not None
        self._notify(None, bytearray(packet))

    async def disconnect(self) -> bool:
        self.drop()
        return True

    async def clear_cache(self) -> bool:
        return True

    def drop(self) -> None:
        """Simulate the link going away."""
        if self.connected:
            self.connected = False
            self._disconnected_callback(self)


@dataclass
class FakeRadio:
    """The simulated radio environment."""

    profiles: dict[str, ToyProfile] = field(default_factory=dict)
    present: set[str] = field(default_factory=set)
    callbacks: dict[str, Any] = field(default_factory=dict)
    clients: list[FakeClient] = field(default_factory=list)
    connect_attempts: int = 0
    #: toys switched off: HA still remembers them, but they no longer advertise
    silent: set[str] = field(default_factory=set)

    def add(self, address: str, profile: ToyProfile, present: bool = True) -> ToyProfile:
        """Place a toy in range; returns its private (mutable) profile."""
        self.profiles[address] = profile = replace(profile)
        if present:
            self.present.add(address)
        return profile

    def client(self, address: str) -> FakeClient:
        return next(c for c in reversed(self.clients) if c.address == address)

    def service_info(self, address: str) -> BluetoothServiceInfoBleak:
        profile = self.profiles[address]
        uuids = [LOVENSE_SERVICE] if profile.model_letter else []
        # a silent toy's last advertisement is long ago
        seen = time.monotonic() - (600 if address in self.silent else 0)
        return make_service_info(address, profile.name, service_uuids=uuids, seen=seen)

    def advertise(self, address: str) -> None:
        """Deliver an advertisement to the integration's callback."""
        self.present.add(address)
        if (callback := self.callbacks.get(address)) is not None:
            callback(self.service_info(address), None)


def make_service_info(
    address: str,
    name: str | None,
    *,
    manufacturer_data: dict[int, bytes] | None = None,
    service_uuids: list[str] | None = None,
    seen: float | None = None,
) -> BluetoothServiceInfoBleak:
    advertisement = AdvertisementData(
        local_name=name,
        manufacturer_data=manufacturer_data or {},
        service_data={},
        service_uuids=service_uuids or [],
        tx_power=None,
        rssi=-60,
        platform_data=(),
    )
    return BluetoothServiceInfoBleak(
        name=name or address,
        address=address,
        rssi=-60,
        manufacturer_data=manufacturer_data or {},
        service_data={},
        service_uuids=service_uuids or [],
        source="esphome-proxy-1",
        device=BLEDevice(address, name, None),
        advertisement=advertisement,
        connectable=True,
        time=time.monotonic() if seen is None else seen,
        tx_power=None,
    )


@pytest.fixture
def radio() -> Generator[FakeRadio]:
    radio = FakeRadio()
    bt = "homeassistant.components.bluetooth"

    def _present(_hass: HomeAssistant, address: str, connectable: bool = True) -> bool:
        return address in radio.present

    def _ble_device(_hass: HomeAssistant, address: str, connectable: bool = True) -> Any:
        if address not in radio.present:
            return None
        return BLEDevice(address, radio.profiles[address].name, None)

    def _last_info(_hass: HomeAssistant, address: str, connectable: bool = True) -> Any:
        return radio.service_info(address) if address in radio.present else None

    def _register(_hass: HomeAssistant, callback: Any, matcher: Any, _mode: Any) -> Any:
        address = matcher["address"]
        radio.callbacks[address] = callback
        return lambda: radio.callbacks.pop(address, None)

    def _discovered(_hass: HomeAssistant, connectable: bool = True) -> list[Any]:
        return [radio.service_info(address) for address in sorted(radio.present)]

    async def _establish(
        _client_class: Any, device: BLEDevice, _name: str, **kwargs: Any
    ) -> FakeClient:
        radio.connect_attempts += 1
        profile = radio.profiles[device.address]
        if profile.fail_connect is not None:
            raise profile.fail_connect
        client = FakeClient(radio, device.address, kwargs["disconnected_callback"])
        radio.clients.append(client)
        return client

    with (
        patch(f"{bt}.async_address_present", _present),
        patch(f"{bt}.async_ble_device_from_address", _ble_device),
        patch(f"{bt}.async_last_service_info", _last_info),
        patch(f"{bt}.async_register_callback", _register),
        patch(f"{bt}.async_discovered_service_info", _discovered),
        patch(f"{bt}.async_scanner_by_source", lambda _hass, _source: None),
        patch("custom_components.lovense_wevibe.connection.establish_connection", _establish),
        patch("homeassistant.components.bluetooth.async_setup", return_value=True),
        patch("homeassistant.components.bluetooth_adapters.async_setup", return_value=True),
    ):
        yield radio


LUSH = ToyProfile(name="LVS-Lush3", services=lovense_services, model_letter="S")
EDGE = ToyProfile(name="LVS-Edge2", services=lovense_services, model_letter="P")
NORA = ToyProfile(name="LVS-Nora", services=lovense_services, model_letter="A")
MAX = ToyProfile(name="LVS-Max", services=lovense_services, model_letter="B")
SOLACE_PRO = ToyProfile(name="LVS-SolacePro", services=lovense_services, model_letter="BA")
GEMINI = ToyProfile(
    name="LVS-Gemini",
    services=lovense_services,
    model_letter="N",
    color=1,
    programs={0: "90", 1: "346797643", 2: "3456990"},
)
SPINEL = ToyProfile(
    name="LVS-Spinel",
    services=lovense_services,
    model_letter="WD",
    heat=(2, 0),
    burst_time=1,  # the app's slider can leave odd values behind
)
BLOOM = ToyProfile(name="Bloom", services=wevibe_services)


def toy_entry(
    address: str = LOVENSE_ADDRESS,
    brand: str = "lovense",
    model_key: str | None = "S",
    adv_name: str = "LVS-Lush3",
    options: dict[str, Any] | None = None,
) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        unique_id=address,
        title=adv_name,
        data={
            CONF_ENTRY_TYPE: ENTRY_TYPE_TOY,
            CONF_ADDRESS: address,
            CONF_BRAND: brand,
            CONF_MODEL_KEY: model_key,
            CONF_ADV_NAME: adv_name,
        },
        options=options or {},
    )


@pytest.fixture(autouse=True)
def linear_outputs(monkeypatch: pytest.MonkeyPatch) -> None:
    """Most tests check exact command levels: no start-level curve.

    The curve itself is tested in test_toy.py (test_perceptual_output_curve).
    """
    monkeypatch.setattr(toy_module, "DEFAULT_START_LEVEL", 0.0)
    # the sleep timer's fade-out runs in real time
    monkeypatch.setattr(pattern_player_module, "FADE_OUT_S", 0.3)


async def wait_for(predicate: Callable[[], bool], timeout: float = 2.0) -> None:
    """Let background tasks run until predicate() holds."""
    async with asyncio.timeout(timeout):
        while not predicate():
            await asyncio.sleep(0.01)


async def setup_toy(
    hass: HomeAssistant,
    radio: FakeRadio,
    profile: ToyProfile = LUSH,
    *,
    connect: bool = True,
    **entry_kwargs: Any,
) -> MockConfigEntry:
    address = entry_kwargs.get("address", LOVENSE_ADDRESS)
    radio.add(address, profile, present=connect)
    entry = toy_entry(**entry_kwargs)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    if connect:
        await wait_for(lambda: entry.runtime_data.toy.connected)
    return entry
