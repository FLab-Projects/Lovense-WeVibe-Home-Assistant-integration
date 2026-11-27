"""Smoke test of the connection layer with a fake Bleak client and HA stubs.

Exercises: connect → identify → variant selection → output command encoding →
battery read → unexpected disconnect → reconnect → shutdown.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "custom_components"))

from conftest import FakeBleakClient

ADDRESS = "AA:BB:CC:DD:EE:FF"


async def _make_device(device_mod):
    from homeassistant.core import HomeAssistant

    hass = HomeAssistant()
    hass.loop = asyncio.get_running_loop()
    return device_mod.ButtplugDevice(hass, ADDRESS, "LVS-Nora")


async def test_full_lifecycle(ble_env):
    device = await _make_device(ble_env)

    await device.async_connect()
    assert device.connected
    # "C" resolves to the Nora definition (vibrate + rotate)
    assert device.model_name == "Lovense Nora"
    assert device.firmware_version == 11
    assert device.protocol.variant == "rotate"

    client = FakeBleakClient.instances[-1]

    # rotate -20: toggle direction once, then speed 20
    await device.async_set_output("rotate", 1, -20)
    assert b"RotateChange;" in client.writes
    assert b"Rotate:20;" in client.writes

    # command history records both directions (for diagnostics)
    history = device.command_history
    assert any(direction == "tx" and "'Rotate:20;'" in payload for _, direction, payload in history)
    assert any(direction == "rx" and "C:11" in payload for _, direction, payload in history)

    # vibrate uses plain Vibrate:
    await device.async_set_output("vibrate", 0, 10)
    assert client.writes[-1] == b"Vibrate:10;"

    # battery reply is parsed from the notification
    assert await device.async_get_battery() == 85

    # unexpected disconnect triggers state change and a scheduled reconnect
    client.disconnected_callback(client)
    await asyncio.sleep(0.01)  # let the disconnect handler run (before backoff ends)
    assert not device.connected

    await asyncio.sleep(0.6)
    assert device.connected
    assert FakeBleakClient.instances[-1] is not client

    # stop-all encodes per-feature zeros for the rotate variant
    await device.async_stop_all()
    new_client = FakeBleakClient.instances[-1]
    assert b"Vibrate:0;" in new_client.writes
    assert b"Rotate:0;" in new_client.writes

    await device.async_shutdown()
    assert not device.connected


async def test_identify_fallback_to_ble_name(ble_env, monkeypatch):
    """When DeviceType is not answered, the BLE name fallback kicks in."""
    FakeBleakClient.reply_map = {b"Battery;": b"50;"}
    monkeypatch.setattr(ble_env, "IDENTIFY_RETRIES", 1)
    monkeypatch.setattr(ble_env, "IDENTIFY_RETRY_DELAY", 0.05)

    device = await _make_device(ble_env)
    await device.async_connect()
    assert device.connected
    # LVS-Edge2 → "EDGE" is not a config key, so the generic definition stays.
    assert device.protocol.variant == "single"
    assert await device.async_get_battery() == 50
    await device.async_shutdown()


async def test_split_reply_accumulation(ble_env, monkeypatch):
    """A reply split across notifications is reassembled by the accumulator."""
    FakeBleakClient.reply_map = {}
    monkeypatch.setattr(ble_env, "IDENTIFY_RETRIES", 1)
    monkeypatch.setattr(ble_env, "IDENTIFY_RETRY_DELAY", 0.05)
    device = await _make_device(ble_env)
    await device.async_connect()
    client = FakeBleakClient.instances[-1]

    battery_task = asyncio.create_task(device.async_get_battery())
    await asyncio.sleep(0.1)
    client.deliver(b"8")
    client.deliver(b"5;")
    assert await battery_task == 85
    await device.async_shutdown()


async def test_stroker_position_movement(ble_env):
    """Solace Pro: position moves arrive as monotonic FSetSite steps."""
    FakeBleakClient.reply_map = {
        b"DeviceType;": b"BA:2:00AA00AA00AA;",
        b"Battery;": b"60;",
    }
    device = await _make_device(ble_env)
    await device.async_connect()
    assert device.protocol.variant == "stroker"
    assert device.model_name == "Lovense Solace Pro"

    device.async_set_position_time(0.3)
    await device.async_set_position(100)
    await asyncio.sleep(0.8)  # 300ms move -> 4 steps of ~100ms

    client = FakeBleakClient.instances[-1]
    steps = [write for write in client.writes if write.startswith(b"FSetSite:")]
    assert steps, "no FSetSite commands were sent"
    assert steps[-1] == b"FSetSite:100;"
    positions = [int(step[len(b"FSetSite:") : -1]) for step in steps]
    assert positions == sorted(positions), "positions must move monotonically"

    # stop holds the current position instead of yanking it to 0
    await device.async_stop_all()
    assert (
        device.protocol.position_goal
        == device.protocol.position_current
    )
    await device.async_shutdown()


async def test_wevibe_connect_and_commands(ble_env):
    """WeVibe: ack-mode binary protocol, name-based identification, no battery."""
    FakeBleakClient.reply_map = {}

    from homeassistant.core import HomeAssistant

    hass = HomeAssistant()
    hass.loop = asyncio.get_running_loop()
    device = ble_env.ButtplugDevice(hass, ADDRESS, "Nova", "wevibe")
    await device.async_connect()
    assert device.connected
    assert device.model_name == "WeVibe Nova"
    assert device.protocol.variant == "dual"

    client = FakeBleakClient.instances[-1]
    wake = bytes([0x0F, 0x03, 0x00, 0x99, 0x00, 0x03, 0x00, 0x00])
    stop = bytes([0x0F, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])
    assert client.writes[:2] == [wake, stop]

    await device.async_set_output("vibrate", 0, 15)
    assert client.writes[-1] == bytes([0x0F, 0x03, 0x00, 0xF0, 0x00, 0x03, 0x00, 0x00])
    assert await device.async_get_battery() is None
    await device.async_stop_all()
    assert client.writes[-1] == stop
    await device.async_shutdown()


async def test_variable_service_uuid_connection(ble_env):
    """A 3rd-gen service UUID not in the static table still connects."""
    from conftest import FakeBleakClient

    FakeBleakClient.reply_map = {
        b"DeviceType;": b"C:11:00AA00AA00AA;",
        b"Battery;": b"85;",
    }
    FakeBleakClient.services_override = {
        "5b300001-0024-4bd4-bbd5-a6920e4c5653": {
            "tx": "5b300002-0024-4bd4-bbd5-a6920e4c5653",
            "rx": "5b300003-0024-4bd4-bbd5-a6920e4c5653",
        }
    }
    device = await _make_device(ble_env)
    await device.async_connect()
    assert device.connected
    assert device.model_name == "Lovense Nora"
    assert await device.async_get_battery() == 85
    await device.async_shutdown()


async def test_no_uart_service_raises_and_logs(ble_env, monkeypatch, caplog):
    """Failure path logs the discovered services for debugging."""
    import pytest
    from bleak import BleakError
    from conftest import FakeBleakClient

    FakeBleakClient.services_override = {
        "ffffffff-0000-1000-8000-00805f9b34fb": {
            "tx": "fffffff0-0000-1000-8000-00805f9b34fb",
            "rx": "fffffff1-0000-1000-8000-00805f9b34fb",
        }
    }
    monkeypatch.setattr(ble_env, "DISCOVERY_RETRY_DELAY", 0.02)
    device = await _make_device(ble_env)
    with pytest.raises(BleakError, match="no lovense UART service"):
        await device.async_connect()
    assert "discovered services" in caplog.text
    assert "ffffffff-0000-1000-8000-00805f9b34fb" in caplog.text
    await device.async_shutdown()


async def test_wevibe8bit_connect_and_commands(ble_env):
    """WeVibe 8-bit: same service, 8-bit speed packets, no init exchange."""
    FakeBleakClient.reply_map = {}

    from homeassistant.core import HomeAssistant

    hass = HomeAssistant()
    hass.loop = asyncio.get_running_loop()
    device = ble_env.ButtplugDevice(hass, ADDRESS, "Nova2", "wevibe-8bit")
    await device.async_connect()
    assert device.connected
    assert device.brand == "wevibe-8bit"
    assert device.model_name and "Nova" in device.model_name
    assert device.protocol.variant == "dual"

    client = FakeBleakClient.instances[-1]
    await device.async_set_output("vibrate", 0, 10)
    assert client.writes[-1] == bytes([0x0F, 0x03, 0x00, 0x03, 0x0D, 0x01, 0x00, 0x00])
    await device.async_stop_all()
    assert client.writes[-1] == bytes([0x0F, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])
    await device.async_shutdown()


async def test_service_discovery_retry(ble_env, monkeypatch):
    """Devices/proxies that deliver services late succeed on the retry."""
    from conftest import FakeBleakClient

    FakeBleakClient.reply_map = {
        b"DeviceType;": b"C:11:00AA00AA00AA;",
        b"Battery;": b"85;",
    }
    FakeBleakClient.empty_first_discovery = True
    monkeypatch.setattr(ble_env, "DISCOVERY_RETRY_DELAY", 0.02)

    device = await _make_device(ble_env)
    await device.async_connect()
    assert device.connected
    assert device.model_name == "Lovense Nora"
    assert FakeBleakClient.instances[-1]._discovery_calls == 2
    await device.async_shutdown()


async def test_bleak3_no_get_services_fallback(ble_env):
    """bleak 3.x has no get_services(): the services property path works."""
    from conftest import FakeBleakClient

    FakeBleakClient.reply_map = {
        b"DeviceType;": b"C:11:00AA00AA00AA;",
        b"Battery;": b"85;",
    }
    FakeBleakClient.no_get_services = True

    device = await _make_device(ble_env)
    await device.async_connect()
    assert device.connected
    assert device.model_name == "Lovense Nora"
    assert await device.async_get_battery() == 85
    await device.async_shutdown()


async def test_bleak3_handle_keyed_service_map(ble_env):
    """bleak 3.x keys the service map by int handles, not UUIDs."""
    from conftest import FakeBleakClient

    FakeBleakClient.reply_map = {
        b"DeviceType;": b"C:11:00AA00AA00AA;",
        b"Battery;": b"85;",
    }
    FakeBleakClient.services_by_handle = True
    FakeBleakClient.services_override = {
        "6e400001-b5a3-f393-e0a9-e50e24dcca9e": {
            "tx": "6e400002-b5a3-f393-e0a9-e50e24dcca9e",
            "rx": "6e400003-b5a3-f393-e0a9-e50e24dcca9e",
        }
    }

    device = await _make_device(ble_env)
    await device.async_connect()
    assert device.connected
    assert device.model_name == "Lovense Nora"
    assert await device.async_get_battery() == 85
    await device.async_shutdown()


async def test_connect_retries_once(ble_env):
    """Transient connect failures are retried via bleak_retry_connector."""
    from conftest import FakeBleakClient

    FakeBleakClient.reply_map = {
        b"DeviceType;": b"C:11:00AA00AA00AA;",
        b"Battery;": b"85;",
    }
    FakeBleakClient.fail_connect_times = 1

    device = await _make_device(ble_env)
    await device.async_connect()
    assert device.connected
    assert FakeBleakClient.instances[-1]._connect_attempts == 2
    await device.async_shutdown()


async def test_generated_pattern_drives_rotation(ble_env):
    """On rotate devices (Nora) the pattern loop drives rotation too."""
    from conftest import FakeBleakClient

    FakeBleakClient.reply_map = {
        b"DeviceType;": b"C:11:00AA00AA00AA;",
        b"Battery;": b"85;",
    }
    device = await _make_device(ble_env)
    await device.async_connect()
    assert ("rotate", 1, 20) in device.pattern_outputs()

    device.set_pattern_intensity(10)
    device.set_pattern_speed(0.05)
    device.set_pattern_mode("wave")
    await asyncio.sleep(0.4)

    client = FakeBleakClient.instances[-1]
    rotates = [write for write in client.writes if write.startswith(b"Rotate:")]
    assert rotates, "pattern loop did not drive rotation"
    assert any(write != b"Rotate:0;" for write in rotates)

    device.set_pattern_mode("off")
    await asyncio.sleep(0.2)
    assert client.writes[-2:] and b"Rotate:0;" in client.writes[-4:]
    await device.async_shutdown()


async def test_single_characteristic_uart(ble_env):
    """LVS-Gateway-style devices: service and characteristic share one UUID."""
    from conftest import FakeBleakClient

    FakeBleakClient.reply_map = {
        b"DeviceType;": b"G:1:00AA00AA00AA;",
        b"Battery;": b"100;",
    }
    FakeBleakClient.services_override = {
        "0000fff0-0000-1000-8000-00805f9b34fb": {
            "tx": "0000fff0-0000-1000-8000-00805f9b34fb",
            "rx": "0000fff0-0000-1000-8000-00805f9b34fb",
        }
    }

    device = await _make_device(ble_env)
    await device.async_connect()
    assert device.connected
    assert device.resolved_service_uuid == "0000fff0-0000-1000-8000-00805f9b34fb"
    # letter "G" is not in the table -> generic single-vibrate definition
    assert device.model_name == "Lovense Device"

    client = FakeBleakClient.instances[-1]
    await device.async_set_output("vibrate", 0, 10)
    assert client.writes[-1] == b"Vibrate:10;"
    assert client.write_flags[-1] is True  # single-char UARTs need GATT acks
    assert await device.async_get_battery() == 100
    await device.async_shutdown()


async def test_services_unavailable_fails_gracefully(ble_env, monkeypatch, caplog):
    """When discovery never succeeds, the failure log stays informative."""
    import pytest
    from bleak import BleakError
    from conftest import FakeBleakClient

    FakeBleakClient.services_raise = True
    FakeBleakClient.no_get_services = True  # bleak 3.x: only the property path
    monkeypatch.setattr(ble_env, "DISCOVERY_RETRY_DELAY", 0.02)

    device = await _make_device(ble_env)
    with pytest.raises(BleakError, match="no lovense UART service"):
        await device.async_connect()
    assert "discovered services: []" in caplog.text
    await device.async_shutdown()


async def test_pattern_drives_constrict_on_max(ble_env):
    """Max: the pattern loop also drives the air pump, and the toggle disables it."""
    from conftest import FakeBleakClient

    FakeBleakClient.reply_map = {
        b"DeviceType;": b"B:335:4C97A168A715;",
        b"Battery;": b"100;",
    }
    device = await _make_device(ble_env)
    await device.async_connect()
    assert device.model_name == "Lovense Max"

    device.set_pattern_intensity(20)
    device.set_pattern_speed(0.05)
    device.set_pattern_mode("wave")
    await asyncio.sleep(0.4)

    client = FakeBleakClient.instances[-1]
    air_writes = [write for write in client.writes if write.startswith(b"Air:")]
    assert air_writes, "pattern did not drive the air pump"
    assert any(write != b"Air:Level:0;" for write in air_writes)

    # disable the air output -> no further Air commands
    device.set_pattern_output_enabled("constrict", False)
    await asyncio.sleep(0.3)
    before = len([write for write in client.writes if write.startswith(b"Air:")])
    await asyncio.sleep(0.3)
    after = len([write for write in client.writes if write.startswith(b"Air:")])
    assert after == before

    device.set_pattern_mode("off")
    await asyncio.sleep(0.2)
    await device.async_shutdown()


async def test_slider_moves_cancel_patterns(ble_env):
    """Moving a static slider stops the generated pattern (mutual exclusion)."""
    from conftest import FakeBleakClient

    FakeBleakClient.reply_map = {
        b"DeviceType;": b"C:11:00AA00AA00AA;",
        b"Battery;": b"85;",
    }
    device = await _make_device(ble_env)
    await device.async_connect()
    modes: list[str] = []
    device.add_pattern_mode_listener(modes.append)

    device.set_pattern_speed(0.05)
    device.set_pattern_mode("wave")
    assert modes[-1] == "wave"
    await asyncio.sleep(0.2)
    client = FakeBleakClient.instances[-1]
    assert any(write.startswith(b"Vibrate:") for write in client.writes)

    before = len(client.writes)
    await device.async_set_output("vibrate", 0, 15)
    assert modes[-1] == "off"
    assert client.writes[-1] == b"Vibrate:15;"
    await asyncio.sleep(0.3)
    assert len(client.writes) == before + 1  # pattern loop no longer writes
    await device.async_shutdown()


async def test_stop_notifies_listeners(ble_env):
    """Stop/power-off notify listeners (sliders reset through them)."""
    from conftest import FakeBleakClient

    FakeBleakClient.reply_map = {
        b"DeviceType;": b"C:11:00AA00AA00AA;",
        b"Battery;": b"85;",
    }
    device = await _make_device(ble_env)
    await device.async_connect()
    events: list[str | None] = []
    device.add_stop_listener(events.append)

    await device.async_stop_all()
    assert events == [None]
    await device.async_power_off()
    assert events == [None, None]

    # disabling a pattern output stops it right now and notifies its type
    device.set_pattern_output_enabled("rotate", False)
    await asyncio.sleep(0.1)
    assert "rotate" in events
    client = FakeBleakClient.instances[-1]
    assert b"Rotate:0;" in client.writes
    await device.async_shutdown()


async def test_presets_and_vibrate_for(ble_env):
    """Presets roundtrip and vibrate_for auto-stops after the timer."""
    from conftest import FakeBleakClient

    FakeBleakClient.reply_map = {
        b"DeviceType;": b"C:11:00AA00AA00AA;",
        b"Battery;": b"85;",
    }
    device = await _make_device(ble_env)
    await device.async_connect()

    # presets
    assert device.presets == []
    name = device.add_preset([5, 0, 10])
    assert name == "Preset 1"
    assert device.presets == [{"name": "Preset 1", "levels": [5, 0, 10]}]
    assert device.preset_pool == [[5, 0, 10]]
    device.set_custom_pattern([1, 2])
    device.load_preset("Preset 1")
    assert device.custom_pattern_levels == [5, 0, 10]

    # vibrate_for: immediate level + auto stop after the timer
    events: list[str | None] = []
    device.add_stop_listener(events.append)
    await device.async_vibrate_for(12, 0.02)  # ~1.2 s
    client = FakeBleakClient.instances[-1]
    assert client.writes[-1] == b"Vibrate:12;"
    await asyncio.sleep(1.8)
    assert events, "auto-stop did not fire"
    await device.async_shutdown()


async def test_pause_zeroes_outputs_and_resumes(ble_env):
    """Pause silences the toy (outputs zeroed) and resume rewrites levels."""
    from conftest import FakeBleakClient

    FakeBleakClient.reply_map = {
        b"DeviceType;": b"C:11:00AA00AA00AA;",
        b"Battery;": b"85;",
    }
    device = await _make_device(ble_env)
    await device.async_connect()
    device.set_pattern_intensity(20)
    device.set_pattern_speed(0.05)
    device.set_pattern_mode("wave")
    await asyncio.sleep(0.4)

    client = FakeBleakClient.instances[-1]
    assert any(write.startswith(b"Vibrate:") for write in client.writes)

    device.set_pattern_paused(True)
    await asyncio.sleep(0.2)
    # pause zeroed the vibrate output (Rotate:0 too)
    assert client.writes[-2:] and b"Vibrate:0;" in client.writes[-3:]
    before = len(client.writes)

    await asyncio.sleep(0.3)
    assert len(client.writes) == before  # silent while paused

    device.set_pattern_paused(False)
    await asyncio.sleep(0.3)
    assert len(client.writes) > before  # resume writes levels again
    await device.async_shutdown()


async def test_secondary_outputs_fall_off_quadratically(ble_env):
    """Air/rotation drop quadratically with the power scale and cut below 10%."""
    from conftest import FakeBleakClient

    FakeBleakClient.reply_map = {
        b"DeviceType;": b"B:335:4C97A168A715;",
        b"Battery;": b"100;",
    }
    device = await _make_device(ble_env)
    await device.async_connect()
    client = FakeBleakClient.instances[-1]

    # 50% volume: vibrate halves, air quarters
    device.set_power_scale(0.5)
    await device.async_set_output("vibrate", 0, 20)
    assert client.writes[-1] == b"Vibrate:10;"
    await device.async_set_output("constrict", 0, 3)
    assert client.writes[-1] == b"Air:Level:1;"

    # 10% and below: secondary outputs cut to zero
    device.set_power_scale(0.1)
    await device.async_set_output("constrict", 0, 3)
    assert client.writes[-1] == b"Air:Level:0;"
    await device.async_set_output("vibrate", 0, 20)
    assert client.writes[-1] == b"Vibrate:2;"

    device.set_power_scale(1.0)
    await device.async_set_output("constrict", 0, 3)
    assert client.writes[-1] == b"Air:Level:3;"
    await device.async_shutdown()


async def test_next_prev_fallback_to_modes(ble_env):
    """With no presets, next/previous cycle the built-in modes."""
    from conftest import FakeBleakClient

    FakeBleakClient.reply_map = {
        b"DeviceType;": b"C:11:00AA00AA00AA;",
        b"Battery;": b"85;",
    }
    device = await _make_device(ble_env)
    await device.async_connect()
    device.set_pattern_mode("wave")
    assert device.next_preset() == "pulse"
    assert device.pattern_mode == "pulse"
    assert device.previous_preset() == "wave"
    assert device.pattern_mode == "wave"
    await device.async_shutdown()
