"""Tests for the Buttplug v4 WebSocket server (messages + session logic)."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "custom_components"))

from custom_components.lovense_wevibe import messages
from custom_components.lovense_wevibe.messages import (
    device_entry,
    device_list,
    encode,
    parse,
    parse_output_command,
    server_info,
)
from custom_components.lovense_wevibe.server import ButtplugServerSession

DEF_EDGE = {
    "name": "Lovense Edge",
    "outputs": [
        {"type": "vibrate", "index": 0, "range": [0, 20]},
        {"type": "vibrate", "index": 1, "range": [0, 20]},
    ],
    "inputs": [],
}
DEF_SOLACE_PRO = {
    "name": "Lovense Solace Pro",
    "outputs": [
        {"type": "hw_position_with_duration", "index": 0, "range": [0, 100]},
        {"type": "oscillate", "index": 0, "range": [0, 20]},
    ],
    "inputs": [],
}


# -- messages ---------------------------------------------------------------

def test_device_entry_groups_features() -> None:
    entry = device_entry(0, "AA", "Lovense Edge", DEF_EDGE)
    assert entry["DeviceIndex"] == 0
    assert entry["DeviceName"] == "AA"
    assert entry["DeviceDisplayName"] == "Lovense Edge"
    assert entry["DeviceFeatures"] == [
        {"FeatureIndex": 0, "FeatureDescription": "", "Output": {"Vibrate": {"Value": [0, 20]}}},
        {"FeatureIndex": 1, "FeatureDescription": "", "Output": {"Vibrate": {"Value": [0, 20]}}},
    ]


def test_device_entry_multi_output_feature() -> None:
    # Solace Pro: position + oscillate share feature index 0.
    entry = device_entry(1, "BB", "Lovense Solace Pro", DEF_SOLACE_PRO)
    feature = entry["DeviceFeatures"][0]
    assert feature["FeatureIndex"] == 0
    assert feature["Output"]["HwPositionWithDuration"] == {
        "Value": [0, 100],
        "Duration": [0, 100000],
    }
    assert feature["Output"]["Oscillate"] == {"Value": [0, 20]}


def test_frame_roundtrip() -> None:
    frame = encode([server_info(1), device_list(0, [])])
    parsed = parse(frame)
    assert parsed == [
        (
            "ServerInfo",
            {
                "Id": 1,
                "ProtocolVersionMajor": 4,
                "ProtocolVersionMinor": 0,
                "MaxPingTime": 0,
                "ServerName": "Home Assistant Buttplug",
            },
        ),
        ("DeviceList", {"Id": 0, "Devices": {}}),
    ]


def test_parse_output_command() -> None:
    assert parse_output_command({"Vibrate": {"Value": 10}}) == ("vibrate", 10.0, None)
    assert parse_output_command(
        {"HwPositionWithDuration": {"Value": 50, "Duration": 3000}}
    ) == ("hw_position_with_duration", 50.0, 3000)


# -- session ----------------------------------------------------------------

class FakeWS:
    """Duck-typed WebSocketResponse: captures outgoing frames."""

    def __init__(self) -> None:
        self.sent: list[str] = []
        self.closed = False

    async def send_str(self, data: str) -> None:
        self.sent.append(data)

    async def close(self) -> None:
        self.closed = True


async def _session_with_device(ble_env, model_reply=b"C:11:00AA00AA00AA;"):
    from conftest import FakeBleakClient
    from homeassistant.core import HomeAssistant

    FakeBleakClient.reply_map = {b"DeviceType;": model_reply, b"Battery;": b"85;"}
    hass = HomeAssistant()
    hass.loop = asyncio.get_running_loop()
    device = ble_env.ButtplugDevice(hass, "AA:BB:CC:DD:EE:FF", "LVS-Nora")
    await device.async_connect()
    hass.data = {"lovense_wevibe_data": {"e1": {"device": device}}}
    ws = FakeWS()
    session = ButtplugServerSession(hass, ws)
    return session, device, ws


def _replies(ws: FakeWS) -> list[tuple[str, dict]]:
    out: list[tuple[str, dict]] = []
    for frame in ws.sent:
        for name, body in parse(frame):
            out.append((name, body))
    return out


async def test_session_requires_handshake(ble_env):
    session, _device, ws = await _session_with_device(ble_env)
    await session._handle_text(json.dumps([{"Ping": {"Id": 1}}]))
    replies = _replies(ws)
    assert replies[0][0] == "Error"
    assert replies[0][1]["ErrorCode"] == messages.ERROR_INIT
    await session._close()


async def test_session_handshake_v4(ble_env):
    session, device, ws = await _session_with_device(ble_env)
    await session._handle_text(
        json.dumps(
            [
                {
                    "RequestServerInfo": {
                        "Id": 1,
                        "ClientName": "TestGame",
                        "ProtocolVersionMajor": 4,
                        "ProtocolVersionMinor": 0,
                    }
                }
            ]
        )
    )
    replies = _replies(ws)
    assert replies[0] == (
        "ServerInfo",
        {
            "Id": 1,
            "ProtocolVersionMajor": 4,
            "ProtocolVersionMinor": 0,
            "MaxPingTime": 0,
            "ServerName": "Home Assistant Buttplug",
        },
    )
    await session._close()
    await device.async_shutdown()


async def test_session_rejects_old_spec(ble_env):
    session, device, ws = await _session_with_device(ble_env)
    await session._handle_text(
        json.dumps([{"RequestServerInfo": {"Id": 1, "ProtocolVersionMajor": 3}}])
    )
    replies = _replies(ws)
    assert replies[0][0] == "Error"
    assert "v4" in replies[0][1]["ErrorMessage"]
    assert ws.closed
    await session._close()
    await device.async_shutdown()


async def test_session_device_list_and_output(ble_env):
    from conftest import FakeBleakClient

    session, device, ws = await _session_with_device(ble_env)
    await session._handle_text(
        json.dumps([{"RequestServerInfo": {"Id": 1, "ProtocolVersionMajor": 4}}])
    )
    await session._handle_text(json.dumps([{"RequestDeviceList": {"Id": 2}}]))
    replies = _replies(ws)
    device_list_reply = next(r for r in replies if r[0] == "DeviceList")
    assert device_list_reply[1]["Id"] == 2
    devices = device_list_reply[1]["Devices"]
    assert list(devices) == ["0"]
    entry = devices["0"]
    assert entry["DeviceDisplayName"] == "Lovense Nora"
    feature = entry["DeviceFeatures"][0]
    assert feature["Output"] == {"Vibrate": {"Value": [0, 20]}}

    client = FakeBleakClient.instances[-1]
    await session._handle_text(
        json.dumps(
            [
                {
                    "OutputCmd": {
                        "Id": 3,
                        "DeviceIndex": 0,
                        "FeatureIndex": 0,
                        "Command": {"Vibrate": {"Value": 10}},
                    }
                }
            ]
        )
    )
    replies = _replies(ws)
    assert ("Ok", {"Id": 3}) in replies
    assert client.writes[-1] == b"Vibrate:10;"

    # unknown device index -> error
    await session._handle_text(
        json.dumps(
            [
                {
                    "OutputCmd": {
                        "Id": 4,
                        "DeviceIndex": 7,
                        "FeatureIndex": 0,
                        "Command": {"Vibrate": {"Value": 1}},
                    }
                }
            ]
        )
    )
    replies = _replies(ws)
    error_reply = [r for r in replies if r[0] == "Error"][-1]
    assert error_reply[1]["Id"] == 4

    await session._close()
    await device.async_shutdown()


async def test_session_stop_cmd_and_fail_safe(ble_env):
    from conftest import FakeBleakClient

    session, device, _ws = await _session_with_device(ble_env)
    await session._handle_text(
        json.dumps([{"RequestServerInfo": {"Id": 1, "ProtocolVersionMajor": 4}}])
    )
    await session._handle_text(json.dumps([{"RequestDeviceList": {"Id": 2}}]))

    client = FakeBleakClient.instances[-1]
    await session._handle_text(
        json.dumps(
            [
                {
                    "OutputCmd": {
                        "Id": 3,
                        "DeviceIndex": 0,
                        "FeatureIndex": 0,
                        "Command": {"Vibrate": {"Value": 10}},
                    }
                }
            ]
        )
    )
    assert client.writes[-1] == b"Vibrate:10;"

    # StopCmd without DeviceIndex stops everything
    before = len(client.writes)
    await session._handle_text(json.dumps([{"StopCmd": {"Id": 4}}]))
    stop_writes = client.writes[before:]
    assert b"Vibrate:0;" in stop_writes and b"Rotate:0;" in stop_writes

    # client disconnect stops outputs this session touched
    await session._handle_text(
        json.dumps(
            [
                {
                    "OutputCmd": {
                        "Id": 5,
                        "DeviceIndex": 0,
                        "FeatureIndex": 0,
                        "Command": {"Vibrate": {"Value": 8}},
                    }
                }
            ]
        )
    )
    assert client.writes[-1] == b"Vibrate:8;"
    before = len(client.writes)
    await session._close()
    stop_writes = client.writes[before:]
    assert b"Vibrate:0;" in stop_writes and b"Rotate:0;" in stop_writes
    await device.async_shutdown()


async def test_session_malformed_frame(ble_env):
    session, device, ws = await _session_with_device(ble_env)
    await session._handle_text("{not json")
    replies = _replies(ws)
    assert replies[0][0] == "Error"
    assert replies[0][1]["ErrorCode"] == messages.ERROR_MSG
    await session._close()
    await device.async_shutdown()


# -- end-to-end through real aiohttp WebSockets --------------------------------

async def test_websocket_end_to_end(ble_env):
    """Full stack: HTTP view -> WebSocketResponse -> session -> fake GATT."""
    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer
    from conftest import FakeBleakClient
    from homeassistant.core import HomeAssistant

    from custom_components.lovense_wevibe.server import ButtplugWebSocketView

    hass = HomeAssistant()
    hass.loop = asyncio.get_running_loop()
    device = ble_env.ButtplugDevice(hass, "AA:BB:CC:DD:EE:FF", "LVS-Nora")
    await device.async_connect()
    hass.data = {"lovense_wevibe_data": {"e1": {"device": device}}}

    app = web.Application()
    app["hass"] = hass
    view = ButtplugWebSocketView()
    # HA registers the bound method per HTTP verb (see hass.http.register_view).
    app.router.add_route("GET", view.url, view.get)

    server = TestServer(app)
    await server.start_server()
    client = TestClient(server)
    await client.start_server()

    ws = await client.ws_connect("/api/lovense_wevibe/ws")
    await ws.send_json(
        [
            {
                "RequestServerInfo": {
                    "Id": 1,
                    "ClientName": "E2E",
                    "ProtocolVersionMajor": 4,
                }
            }
        ]
    )
    reply = await ws.receive_json()
    assert reply[0]["ServerInfo"]["Id"] == 1
    assert reply[0]["ServerInfo"]["ServerName"] == "Home Assistant Buttplug"

    await ws.send_json([{"RequestDeviceList": {"Id": 2}}])
    reply = await ws.receive_json()
    assert reply[0]["DeviceList"]["Id"] == 2
    assert list(reply[0]["DeviceList"]["Devices"]) == ["0"]

    fake_client = FakeBleakClient.instances[-1]
    await ws.send_json(
        [
            {
                "OutputCmd": {
                    "Id": 3,
                    "DeviceIndex": 0,
                    "FeatureIndex": 0,
                    "Command": {"Vibrate": {"Value": 9}},
                }
            }
        ]
    )
    reply = await ws.receive_json()
    assert reply[0] == {"Ok": {"Id": 3}}
    await asyncio.sleep(0.05)
    assert fake_client.writes[-1] == b"Vibrate:9;"

    # closing the connection triggers the fail-safe stop
    before = len(fake_client.writes)
    await ws.close()
    await asyncio.sleep(0.1)
    stop_writes = fake_client.writes[before:]
    assert b"Vibrate:0;" in stop_writes and b"Rotate:0;" in stop_writes

    await client.close()
    await device.async_shutdown()
