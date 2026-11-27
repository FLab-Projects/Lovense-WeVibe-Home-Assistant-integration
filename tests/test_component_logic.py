"""Tests for config-flow matching and coordinator resilience."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "custom_components"))

from custom_components.lovense_wevibe.config_flow import matches_lovense


def test_matches_lovense_by_name() -> None:
    info = SimpleNamespace(name="LVS-Edge2", address="AA", manufacturer_data={})
    assert matches_lovense(info)
    info = SimpleNamespace(name="LOVE-A011", address="AA", manufacturer_data={})
    assert matches_lovense(info)


def test_matches_lovense_by_manufacturer_data() -> None:
    info = SimpleNamespace(
        name=None, address="AA", manufacturer_data={620: bytes([255, 33, 1])}
    )
    assert matches_lovense(info)


def test_matches_lovense_rejects_others() -> None:
    assert not matches_lovense(
        SimpleNamespace(name="Some sensor", address="AA", manufacturer_data={})
    )
    assert not matches_lovense(
        SimpleNamespace(name=None, address="AA", manufacturer_data={620: bytes([1, 2])})
    )
    assert not matches_lovense(
        SimpleNamespace(name=None, address="AA", manufacturer_data={})
    )


async def test_coordinator_keeps_last_battery_on_read_failure(ble_env, monkeypatch):
    """A failed battery read must not take entities unavailable."""
    from homeassistant.core import HomeAssistant

    from custom_components.lovense_wevibe.coordinator import ButtplugCoordinator

    hass = HomeAssistant()
    hass.loop = asyncio.get_running_loop()
    monkeypatch.setattr(ble_env, "IDENTIFY_RETRIES", 1)
    monkeypatch.setattr(ble_env, "IDENTIFY_RETRY_DELAY", 0.05)
    monkeypatch.setattr(ble_env, "PING_INTERVAL", 3600.0)

    device = ble_env.ButtplugDevice(hass, "AA:BB:CC:DD:EE:FF", "LVS-Edge2")
    coordinator = ButtplugCoordinator(hass, device)

    # disconnected: data still returned, connected=False
    data = await coordinator._async_update_data()
    assert data["connected"] is False

    # connected device whose battery read fails: last value is kept
    coordinator._last_battery = 85
    device.connected = True
    coordinator.data = coordinator._build_data(85)
    data = await coordinator._async_update_data()
    assert data["battery"] == 85
    assert data["connected"] is True

    await device.async_shutdown()


def _device_with_definition(ble_env, model_key: str):
    device = ble_env.ButtplugDevice(None, "AA:BB:CC:DD:EE:FF")
    device._apply_definition(model_key)
    return device


def test_number_plan_for_stroker(ble_env):
    from custom_components.lovense_wevibe.number import build_number_entities

    device = _device_with_definition(ble_env, "BA")
    plan = build_number_entities(device)
    assert [kind for kind, _, _ in plan] == ["position", "output", "position_time"]
    assert [description.translation_key for _, _, description in plan] == [
        "position",
        "oscillation",
        "position_time",
    ]


def test_number_plan_for_dual_vibrator(ble_env):
    from custom_components.lovense_wevibe.number import build_number_entities

    device = _device_with_definition(ble_env, "P")  # Edge: two vibrators
    plan = build_number_entities(device)
    assert [kind for kind, _, _ in plan] == [
        "output",
        "output",
        "pattern_intensity",
        "pattern_speed",
        "pattern_smoothness",
    ]
    assert [description.translation_key for _, _, description in plan] == [
        "vibration",
        "vibration",
        "pattern_intensity",
        "pattern_speed",
        "pattern_smoothness",
    ]


def test_number_plan_for_nora(ble_env):
    from custom_components.lovense_wevibe.number import build_number_entities

    device = _device_with_definition(ble_env, "C")  # Nora: vibrate + rotate
    plan = build_number_entities(device)
    assert [description.translation_key for _, _, description in plan][:2] == [
        "vibration",
        "rotation",
    ]
    assert [kind for kind, _, _ in plan][-3:] == [
        "pattern_intensity",
        "pattern_speed",
        "pattern_smoothness",
    ]


# -- config flow ------------------------------------------------------------

async def test_config_flow_user_without_devices():
    import homeassistant.components.bluetooth as bt

    from custom_components.lovense_wevibe.config_flow import (
        ConfigFlow as ButtplugConfigFlow,
    )

    bt.async_discovered_service_info = lambda hass, connectable=True: []
    flow = ButtplugConfigFlow()
    flow.hass = None
    result = await flow.async_step_user()
    assert result == {"result": "form"}
    assert flow._last_form["errors"]["base"] == "no_devices_found"
    placeholders = flow._last_form["description_placeholders"]
    assert placeholders["count"] == "0"
    assert placeholders["names"] == "—"


async def test_config_flow_no_devices_lists_what_ha_sees():
    import homeassistant.components.bluetooth as bt

    from custom_components.lovense_wevibe.config_flow import (
        ConfigFlow as ButtplugConfigFlow,
    )

    bt.async_discovered_service_info = lambda hass, connectable=True: [
        SimpleNamespace(address="FF", name="Some random gadget"),
        SimpleNamespace(address="EE", name=None),
    ]
    flow = ButtplugConfigFlow()
    flow.hass = None
    await flow.async_step_user()
    placeholders = flow._last_form["description_placeholders"]
    assert placeholders["count"] == "2"
    assert "Some random gadget" in placeholders["names"]


async def test_config_flow_user_pick_device():
    import homeassistant.components.bluetooth as bt

    from custom_components.lovense_wevibe.config_flow import (
        ConfigFlow as ButtplugConfigFlow,
    )

    discovered = [
        SimpleNamespace(address="AA", name="LVS-Edge2", manufacturer_data={})
    ]
    bt.async_discovered_service_info = lambda hass, connectable=True: discovered
    flow = ButtplugConfigFlow()
    flow.hass = None
    result = await flow.async_step_user()
    assert result == {"result": "form"}
    # the select schema must expose the device address
    schema = flow._last_form["data_schema"]
    assert next(iter(schema.schema)).schema == "address"

    result = await flow.async_step_user({"address": "AA"})
    assert flow._created == ("LVS-Edge2", {"address": "AA", "device_name": "LVS-Edge2", "brand": "lovense"})


async def test_config_flow_bluetooth_discovery_and_confirm():
    from custom_components.lovense_wevibe.config_flow import (
        ConfigFlow as ButtplugConfigFlow,
    )

    flow = ButtplugConfigFlow()
    flow.hass = None
    result = await flow.async_step_bluetooth(
        SimpleNamespace(address="BB", name="LVS-Lush3")
    )
    assert flow.unique_id == "BB"
    assert result == {"result": "form"}
    assert flow._last_form["description_placeholders"]["address"] == "BB"

    result = await flow.async_step_confirm({})
    assert flow._created == ("LVS-Lush3", {"address": "BB", "device_name": "LVS-Lush3", "brand": "lovense"})


# -- preset select entity ----------------------------------------------------

async def test_diagnostics_report(ble_env):
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

    from custom_components.lovense_wevibe.const import DATA_KEY
    from custom_components.lovense_wevibe.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    hass = HomeAssistant()
    hass.loop = asyncio.get_running_loop()
    device = ble_env.ButtplugDevice(hass, "AA:BB:CC:DD:EE:FF", "LVS-Nora")
    await device.async_connect()
    hass.data = {DATA_KEY: {"test": {"device": device, "coordinator": None}}}

    report = await async_get_config_entry_diagnostics(hass, ConfigEntry())
    assert report["device"]["connected"] is True
    assert report["device"]["model_name"] == "Lovense Nora"
    assert report["device"]["variant"] == "rotate"
    assert report["device"]["last_write_ago_s"] is not None
    await device.async_shutdown()


# -- WeVibe brand ------------------------------------------------------------

def test_brand_for_advertisement() -> None:
    from custom_components.lovense_wevibe.config_flow import brand_for_advertisement

    assert (
        brand_for_advertisement(
            SimpleNamespace(name="LVS-Edge2", address="AA", manufacturer_data={})
        )
        == "lovense"
    )
    assert (
        brand_for_advertisement(
            SimpleNamespace(name="Bloom", address="AA", manufacturer_data={})
        )
        == "wevibe"
    )
    assert (
        brand_for_advertisement(
            SimpleNamespace(name="Nova2", address="AA", manufacturer_data={})
        )
        == "wevibe-8bit"
    )
    assert (
        brand_for_advertisement(
            SimpleNamespace(name="Random", address="AA", manufacturer_data={})
        )
        is None
    )
    # Lovense devices advertising only their GATT service UUID (e.g. old Max)
    assert (
        brand_for_advertisement(
            SimpleNamespace(
                name=None,
                address="AA",
                manufacturer_data={},
                service_uuids=["0000fff0-0000-1000-8000-00805f9b34fb"],
            )
        )
        == "lovense"
    )
    assert (
        brand_for_advertisement(
            SimpleNamespace(
                name=None,
                address="AA",
                manufacturer_data={},
                service_uuids=["11111111-2222-3333-4444-555555555555"],
            )
        )
        is None
    )


async def test_config_flow_wevibe_discovery():
    from custom_components.lovense_wevibe.config_flow import (
        ConfigFlow as ButtplugConfigFlow,
    )

    flow = ButtplugConfigFlow()
    flow.hass = None
    await flow.async_step_bluetooth(SimpleNamespace(address="CC", name="Bloom"))
    assert flow.unique_id == "CC"
    await flow.async_step_confirm({})
    assert flow._created == (
        "Bloom",
        {"address": "CC", "device_name": "Bloom", "brand": "wevibe"},
    )


def test_number_plan_for_wevibe_dual(ble_env):
    from custom_components.lovense_wevibe.number import build_number_entities

    device = ble_env.ButtplugDevice(None, "AA:BB:CC:DD:EE:FF", "Nova", "wevibe")
    device._apply_definition("Nova")
    plan = build_number_entities(device)
    assert [kind for kind, _, _ in plan][:2] == ["output", "output"]
    assert [description.translation_key for _, _, description in plan][:2] == [
        "vibration",
        "vibration",
    ]


# -- services ----------------------------------------------------------------

async def test_register_services_via_platform():
    from homeassistant.core import HomeAssistant

    from custom_components.lovense_wevibe import services as services_mod

    class FakePlatform:
        def __init__(self) -> None:
            self.registrations = []

        def async_register_entity_service(self, name, schema, func, **kwargs):
            self.registrations.append((name, func))

    platform = FakePlatform()
    hass = HomeAssistant()
    services_mod.register_services(hass, platform_provider=lambda: platform)
    assert [name for name, _ in platform.registrations] == [
        "vibrate_pattern",
        "vibrate_for",
    ]


async def test_vibrate_pattern_handler():
    import asyncio
    from types import SimpleNamespace

    from homeassistant.core import HomeAssistant

    from custom_components.lovense_wevibe import services as services_mod
    from custom_components.lovense_wevibe.coordinator import ButtplugCoordinator
    from custom_components.lovense_wevibe.entity import ButtplugEntity

    class FakeDevice:
        def __init__(self) -> None:
            self.address = "AA"
            self.model_name = None
            self.adv_name = None
            self.firmware_version = None
            self.patterns = []

        def async_run_pattern(self, levels, step):
            self.patterns.append((levels, step))

    hass = HomeAssistant()
    hass.loop = asyncio.get_running_loop()
    fake = FakeDevice()
    coordinator = ButtplugCoordinator(hass, fake)
    entity = ButtplugEntity(coordinator, fake)
    target = SimpleNamespace(entities=[entity])
    call = SimpleNamespace(data={"pattern": "5,0,10", "step_time": 0.5})

    await services_mod._handle_vibrate_pattern(target, call)
    assert fake.patterns == [([5, 0, 10], 0.5)]


def test_parse_pattern_validation():
    from homeassistant.exceptions import HomeAssistantError

    from custom_components.lovense_wevibe import services as services_mod

    assert services_mod._parse_pattern(" 5 , 0 ,10 ") == [5, 0, 10]
    for bad in ("25", "0,21", "abc", ""):
        try:
            services_mod._parse_pattern(bad)
        except HomeAssistantError:
            continue
        raise AssertionError(f"expected HomeAssistantError for {bad!r}")


# -- integration setup / unload ---------------------------------------------

async def test_setup_entry_registers_unloads(ble_env):
    """async_setup_entry: connects, registers per-matcher unload callables,
    registers the WS view once; async_unload_entry stops the device."""
    import importlib

    from homeassistant.core import HomeAssistant

    from custom_components.lovense_wevibe.const import DATA_KEY

    integration = importlib.import_module("custom_components.lovense_wevibe")

    hass = HomeAssistant()
    hass.loop = asyncio.get_running_loop()
    unloads = []
    entry = SimpleNamespace(
        entry_id="e1",
        data={
            "address": "AA:BB:CC:DD:EE:00",
            "device_name": "LVS-Nora",
            "brand": "lovense",
        },
        options={},
        async_on_unload=lambda fn: unloads.append(fn),
    )

    assert await integration.async_setup_entry(hass, entry) is True
    # lovense: LVS-* + LOVE-* + manufacturer data + resolved service UUID
    # + the preset-persistence listener
    assert len(unloads) == 5
    for unload in unloads:
        assert callable(unload)
        unload()  # plain callables — the previous [None, None, None] bug
    assert len(hass.http.registered) == 2
    urls = {view.url for view in hass.http.registered}
    assert urls == {"/api/lovense_wevibe/ws", "/api/buttplug/ws"}
    device = hass.data[DATA_KEY]["e1"]["device"]
    assert device.connected

    assert await integration.async_unload_entry(hass, entry) is True
    assert "e1" not in hass.data[DATA_KEY]
    assert not device.connected


# -- options flow / level cap ------------------------------------------------

async def test_options_flow_max_level():
    from homeassistant.core import HomeAssistant

    from custom_components.lovense_wevibe.config_flow import ButtplugOptionsFlow

    hass = HomeAssistant()
    entry = SimpleNamespace(entry_id="e1", options={})
    flow = ButtplugOptionsFlow(entry)
    flow.hass = hass

    result = await flow.async_step_init()
    assert result == {"result": "form"}
    # default cap is 20
    schema = flow._last_form["data_schema"]
    assert next(iter(schema.schema)).schema == "max_level"
    assert schema({})["max_level"] == 20

    result = await flow.async_step_init({"max_level": 12})
    assert flow._created == ("", {"max_level": 12})


async def test_max_level_caps_outputs(ble_env):
    """The user threshold clamps vibrate and rotate magnitudes."""
    import asyncio

    from conftest import FakeBleakClient
    from homeassistant.core import HomeAssistant

    FakeBleakClient.reply_map = {
        b"DeviceType;": b"C:11:00AA00AA00AA;",
        b"Battery;": b"85;",
    }
    hass = HomeAssistant()
    hass.loop = asyncio.get_running_loop()
    device = ble_env.ButtplugDevice(hass, "AA:BB:CC:DD:EE:FF", "LVS-Nora")
    device.max_level = 10
    await device.async_connect()

    client = FakeBleakClient.instances[-1]
    await device.async_set_output("vibrate", 0, 20)
    assert client.writes[-1] == b"Vibrate:10;"
    await device.async_set_output("rotate", 1, -20)
    assert b"Rotate:10;" in client.writes  # magnitude capped, direction kept
    # pattern engine cap follows the threshold
    assert device.max_vibrate_level() == 10
    await device.async_shutdown()


async def test_number_ranges_respect_max_level(ble_env):
    from custom_components.lovense_wevibe.coordinator import ButtplugCoordinator
    from custom_components.lovense_wevibe.number import (
        ButtplugNumber,
        build_number_entities,
    )

    device = ble_env.ButtplugDevice(None, "AA:BB:CC:DD:EE:FF", "LVS-Nora")
    device.max_level = 8
    device._apply_definition("C")  # Nora: vibrate 0-20 + rotate -20..20
    coordinator = ButtplugCoordinator(None, device)
    plan = build_number_entities(device)
    vibrate = next(
        (o, d) for k, o, d in plan if k == "output" and o["type"] == "vibrate"
    )
    rotate = next(
        (o, d) for k, o, d in plan if k == "output" and o["type"] == "rotate"
    )
    v_entity = ButtplugNumber(coordinator, device, vibrate[0], vibrate[1])
    r_entity = ButtplugNumber(coordinator, device, rotate[0], rotate[1])
    assert v_entity.native_max_value == 8
    assert r_entity.native_min_value == -8
    assert r_entity.native_max_value == 8
    intensity = next(d for k, o, d in plan if k == "pattern_intensity")
    assert intensity.native_max_value == 8


def test_fake_ble_device_survives_linux_connected_check(ble_env):
    """GitHub CI runs on Linux, where bleak_retry_connector inspects
    device.details before connecting — the fake must answer gracefully."""
    import asyncio

    from bleak_retry_connector import bluez

    from conftest import FakeBLEDevice

    device = FakeBLEDevice()
    # the check short-circuits on a details dict without "path" (no D-Bus)
    assert asyncio.run(bluez.get_connected_devices(device)) == []
