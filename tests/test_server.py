"""Buttplug server: access rules, stable indices and command translation."""

from __future__ import annotations

import json
from typing import Any

import aiohttp
from homeassistant.const import CONF_PORT
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.lovense_wevibe.const import (
    CONF_ENTRY_TYPE,
    CONF_LOCAL_ONLY,
    CONF_REQUIRE_TOKEN,
    CONF_TOKEN,
    DOMAIN,
    ENTRY_TYPE_SERVER,
    SERVER_UNIQUE_ID,
)
from custom_components.lovense_wevibe.server import is_local_address

from .conftest import (
    BLOOM,
    LOVENSE_ADDRESS,
    WEVIBE_ADDRESS,
    FakeRadio,
    setup_toy,
    wait_for,
)

TOKEN = "s3cret-token-value"

pytestmark = pytest.mark.usefixtures("socket_enabled")


async def _setup_server(hass: HomeAssistant, port: int, **options: Any) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=SERVER_UNIQUE_ID,
        title="Buttplug server",
        data={CONF_ENTRY_TYPE: ENTRY_TYPE_SERVER, CONF_TOKEN: TOKEN},
        options={CONF_PORT: port, CONF_LOCAL_ONLY: True, CONF_REQUIRE_TOKEN: False, **options},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


class Client:
    """Minimal Buttplug client."""

    def __init__(self, ws: aiohttp.ClientWebSocketResponse) -> None:
        self.ws = ws
        self._id = 0

    async def call(self, name: str, **body: Any) -> tuple[str, dict[str, Any]]:
        self._id += 1
        await self.ws.send_str(json.dumps([{name: {"Id": self._id, **body}}]))
        return await self.receive()

    async def receive(self) -> tuple[str, dict[str, Any]]:
        message = json.loads(await self.ws.receive_str(timeout=2))
        ((name, body),) = message[0].items()
        return name, body

    async def handshake(self) -> None:
        name, body = await self.call(
            "RequestServerInfo", ClientName="test", ProtocolVersionMajor=4, ProtocolVersionMinor=0
        )
        assert name == "ServerInfo"
        assert body["ProtocolVersionMajor"] == 4


async def test_full_session(hass: HomeAssistant, radio: FakeRadio, unused_tcp_port: int) -> None:
    lush = await setup_toy(hass, radio, options={"max_level": 15})
    bloom = await setup_toy(
        hass,
        radio,
        BLOOM,
        address=WEVIBE_ADDRESS,
        brand="wevibe",
        model_key="Bloom",
        adv_name="Bloom",
    )
    await _setup_server(hass, unused_tcp_port)

    async with (
        aiohttp.ClientSession() as session,
        session.ws_connect(f"ws://127.0.0.1:{unused_tcp_port}/") as ws,
    ):
        client = Client(ws)
        name, body = await client.call("RequestDeviceList")
        assert name == "Error"  # handshake first
        await client.handshake()

        name, body = await client.call("RequestDeviceList")
        devices = body["Devices"]
        indices = {d["DeviceName"]: d["DeviceIndex"] for d in devices.values()}
        assert indices == {LOVENSE_ADDRESS: 0, WEVIBE_ADDRESS: 1}
        lush_info = devices["0"]["DeviceFeatures"][0]["Output"]["Vibrate"]
        assert lush_info["Value"] == [0, 15]  # user cap is advertised

        name, _ = await client.call(
            "OutputCmd", DeviceIndex=0, FeatureIndex=0, Command={"Vibrate": {"Value": 20}}
        )
        assert name == "Ok"
        await wait_for(lambda: radio.client(LOVENSE_ADDRESS).writes[-1] == b"Vibrate:15;")

        # the Lush drops out: the Bloom keeps index 1
        radio.client(LOVENSE_ADDRESS).drop()
        radio.present.discard(LOVENSE_ADDRESS)
        name, body = await client.receive()
        assert name == "DeviceList"
        assert list(body["Devices"]) == ["1"]
        name, _ = await client.call(
            "OutputCmd", DeviceIndex=1, FeatureIndex=0, Command={"Vibrate": {"Value": 7}}
        )
        assert name == "Ok"
        bloom_client = radio.client(WEVIBE_ADDRESS)
        await wait_for(lambda: bloom_client.writes[-1][3] == 0x77)

        name, body = await client.call(
            "OutputCmd", DeviceIndex=1, FeatureIndex=5, Command={"Vibrate": {"Value": 1}}
        )
        assert name == "Error"
        await ws.send_str("not json")
        name, body = await client.receive()
        assert name == "Error"

    # closing the session stops what it touched
    await wait_for(lambda: bloom_client.writes[-1] == bytes([0x0F, 0, 0, 0, 0, 0, 0, 0]))
    # game traffic never moves the sliders (no recorder churn)
    assert bloom.runtime_data.toy.requested_level("vibrate", 0) == 0
    assert lush.state.name == "LOADED"


# aiohttp re-arms the heartbeat timer when the client's close frame arrives
# after the server closed the socket; the timer is harmless.
@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_version_mismatch(
    expected_lingering_timers: bool, hass: HomeAssistant, radio: FakeRadio, unused_tcp_port: int
) -> None:
    await _setup_server(hass, unused_tcp_port)
    async with (
        aiohttp.ClientSession() as session,
        session.ws_connect(f"ws://127.0.0.1:{unused_tcp_port}") as ws,
    ):
        client = Client(ws)
        name, _ = await client.call("RequestServerInfo", ClientName="old", ProtocolVersionMajor=3)
        assert name == "Error"
        message = await ws.receive(timeout=2)
        assert message.type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED)


async def test_token_required(hass: HomeAssistant, radio: FakeRadio, unused_tcp_port: int) -> None:
    await _setup_server(hass, unused_tcp_port, **{CONF_REQUIRE_TOKEN: True})
    async with aiohttp.ClientSession() as session:
        with pytest.raises(aiohttp.WSServerHandshakeError) as err:
            await session.ws_connect(f"ws://127.0.0.1:{unused_tcp_port}/")
        assert err.value.status == 403
        with pytest.raises(aiohttp.WSServerHandshakeError):
            await session.ws_connect(f"ws://127.0.0.1:{unused_tcp_port}/wrong")
        async with session.ws_connect(f"ws://127.0.0.1:{unused_tcp_port}/{TOKEN}") as ws:
            await Client(ws).handshake()


async def test_port_in_use(hass: HomeAssistant, radio: FakeRadio, unused_tcp_port: int) -> None:
    first = await _setup_server(hass, unused_tcp_port)
    assert first.state.name == "LOADED"
    second = MockConfigEntry(
        domain=DOMAIN,
        unique_id="other",
        data={CONF_ENTRY_TYPE: ENTRY_TYPE_SERVER, CONF_TOKEN: TOKEN},
        options={CONF_PORT: unused_tcp_port},
    )
    second.add_to_hass(hass)
    await hass.config_entries.async_setup(second.entry_id)
    assert second.state.name == "SETUP_RETRY"


@pytest.mark.parametrize(
    ("remote", "local"),
    [
        ("127.0.0.1", True),
        ("192.168.1.20", True),
        ("10.0.0.5", True),
        ("fe80::1", True),
        ("::ffff:192.168.1.2", True),
        ("8.8.8.8", False),
        ("2001:4860:4860::8888", False),
        (None, False),
        ("garbage", False),
    ],
)
def test_is_local_address(remote: str | None, local: bool) -> None:
    assert is_local_address(remote) is local


async def test_stop_all_is_an_emergency_stop(
    hass: HomeAssistant, radio: FakeRadio, unused_tcp_port: int
) -> None:
    lush = await setup_toy(hass, radio)
    bloom = await setup_toy(
        hass,
        radio,
        BLOOM,
        address=WEVIBE_ADDRESS,
        brand="wevibe",
        model_key="Bloom",
        adv_name="Bloom",
    )
    await _setup_server(hass, unused_tcp_port)
    bloom.runtime_data.player.async_play_sequence([10, 10])
    async with (
        aiohttp.ClientSession() as session,
        session.ws_connect(f"ws://127.0.0.1:{unused_tcp_port}/") as ws,
    ):
        client = Client(ws)
        await client.handshake()
        await client.call("RequestDeviceList")
        await client.call(
            "OutputCmd", DeviceIndex=0, FeatureIndex=0, Command={"Vibrate": {"Value": 12}}
        )
        await wait_for(lambda: radio.client(LOVENSE_ADDRESS).writes[-1] == b"Vibrate:12;")

        await hass.services.async_call(DOMAIN, "stop_all", {}, blocking=True)

        # the game client is dropped, every toy is off, nothing plays
        message = await ws.receive(timeout=2)
        assert message.type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED)
    await wait_for(lambda: radio.client(LOVENSE_ADDRESS).writes[-1] == b"Vibrate:0;")
    assert not bloom.runtime_data.player.playing
    assert not lush.runtime_data.player.playing
