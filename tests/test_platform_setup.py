"""Platform-setup regression tests: every platform must read runtime data
from hass.data[DATA_KEY] and produce its entities (this exact bug broke all
four platforms on real HA after the DATA_KEY refactor)."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "custom_components"))

from conftest import FakeBleakClient


async def _setup_entry_env(ble_env):
    """Connect a Nora and build the runtime data dict exactly like __init__."""
    from homeassistant.core import HomeAssistant

    from custom_components.lovense_wevibe.const import DATA_KEY
    from custom_components.lovense_wevibe.coordinator import ButtplugCoordinator

    hass = HomeAssistant()
    hass.loop = asyncio.get_running_loop()
    device = ble_env.ButtplugDevice(hass, "AA:BB:CC:DD:EE:FF", "LVS-Nora")
    await device.async_connect()
    coordinator = ButtplugCoordinator(hass, device)
    coordinator.data = coordinator._build_data(None)  # first refresh done
    hass.data = {DATA_KEY: {"e1": {"device": device, "coordinator": coordinator}}}
    entry = SimpleNamespace(entry_id="e1")
    return hass, device, coordinator, entry


def _collector():
    entities = []

    def add_entities(ents):
        entities.extend(ents)

    return add_entities, entities


async def test_number_platform_setup(ble_env):
    from custom_components.lovense_wevibe import number as platform

    hass, device, _coordinator, entry = await _setup_entry_env(ble_env)
    add_entities, entities = _collector()
    await platform.async_setup_entry(hass, entry, add_entities)
    assert [entity.name for entity in entities] == [
        "vibration",
        "rotation",
        "pattern_intensity",
        "pattern_speed",
        "pattern_smoothness",
    ]
    assert entities[0].unique_id == f"{device.address}_vibrate_0"
    assert entities[1].native_min_value == -20  # Nora rotation is signed


async def test_sensor_platform_setup(ble_env):
    from custom_components.lovense_wevibe import sensor as platform
    from custom_components.lovense_wevibe.const import DOMAIN

    hass, _device, _coordinator, entry = await _setup_entry_env(ble_env)
    add_entities, entities = _collector()
    await platform.async_setup_entry(hass, entry, add_entities)
    assert [entity.name for entity in entities] == ["model", "battery", "firmware"]
    assert hass.data[DOMAIN]["_pattern_service"] is True  # service registered once


async def test_button_platform_setup(ble_env):
    from custom_components.lovense_wevibe import button as platform

    hass, _device, _coordinator, entry = await _setup_entry_env(ble_env)
    add_entities, entities = _collector()
    await platform.async_setup_entry(hass, entry, add_entities)
    assert [entity.name for entity in entities] == ["save_preset"]


async def test_binary_sensor_platform_setup(ble_env):
    from custom_components.lovense_wevibe import binary_sensor as platform

    hass, _device, _coordinator, entry = await _setup_entry_env(ble_env)
    add_entities, entities = _collector()
    await platform.async_setup_entry(hass, entry, add_entities)
    assert [entity.name for entity in entities] == ["connected"]
    entity = entities[0]
    assert entity.is_on is True  # connected Nora
    assert entity.available is True  # always available, even when offline


async def test_wevibe_platforms_no_battery(ble_env):
    """WeVibe: no battery/power-off/preset entities, vibration only."""
    from homeassistant.core import HomeAssistant

    from custom_components.lovense_wevibe import button, number, sensor
    from custom_components.lovense_wevibe.const import DATA_KEY
    from custom_components.lovense_wevibe.coordinator import ButtplugCoordinator

    FakeBleakClient.reply_map = {}
    hass = HomeAssistant()
    hass.loop = asyncio.get_running_loop()
    device = ble_env.ButtplugDevice(hass, "AA:BB:CC:DD:EE:FF", "Nova", "wevibe")
    await device.async_connect()
    coordinator = ButtplugCoordinator(hass, device)
    hass.data = {DATA_KEY: {"e1": {"device": device, "coordinator": coordinator}}}
    entry = SimpleNamespace(entry_id="e1")

    add_entities, entities = _collector()
    await number.async_setup_entry(hass, entry, add_entities)
    assert [entity.name for entity in entities] == [
        "vibration",
        "vibration",
        "pattern_intensity",
        "pattern_speed",
        "pattern_smoothness",
    ]

    add_entities, entities = _collector()
    await sensor.async_setup_entry(hass, entry, add_entities)
    assert [entity.name for entity in entities] == ["model"]

    add_entities, entities = _collector()
    await button.async_setup_entry(hass, entry, add_entities)
    assert [entity.name for entity in entities] == ["save_preset"]
    await device.async_shutdown()


async def test_switch_platform_setup(ble_env):
    from custom_components.lovense_wevibe import switch as platform

    hass, device, _coordinator, entry = await _setup_entry_env(ble_env)
    add_entities, entities = _collector()
    await platform.async_setup_entry(hass, entry, add_entities)
    assert [entity.name for entity in entities] == [
        "pattern_output_vibration",
        "pattern_output_rotation",
    ]
    rotation = entities[1]
    assert rotation.is_on is True
    await rotation.async_turn_off()
    assert device.pattern_output_enabled("rotate") is False
    await rotation.async_turn_on()
    assert device.pattern_output_enabled("rotate") is True


async def test_switch_platform_max_has_air(ble_env):
    from types import SimpleNamespace

    from homeassistant.core import HomeAssistant

    from custom_components.lovense_wevibe import switch as platform
    from custom_components.lovense_wevibe.const import DATA_KEY
    from custom_components.lovense_wevibe.coordinator import ButtplugCoordinator

    hass = HomeAssistant()
    device = ble_env.ButtplugDevice(hass, "AA:BB:CC:DD:EE:FF")
    device._apply_definition("B")  # Max: vibrate + constrict
    coordinator = ButtplugCoordinator(hass, device)
    hass.data = {DATA_KEY: {"e1": {"device": device, "coordinator": coordinator}}}
    entry = SimpleNamespace(entry_id="e1")

    add_entities, entities = _collector()
    await platform.async_setup_entry(hass, entry, add_entities)
    assert [entity.name for entity in entities] == [
        "pattern_output_vibration",
        "pattern_output_air",
    ]


async def test_text_platform_custom_pattern(ble_env):
    from types import SimpleNamespace

    from homeassistant.core import HomeAssistant

    from custom_components.lovense_wevibe import text as platform
    from custom_components.lovense_wevibe.const import DATA_KEY
    from custom_components.lovense_wevibe.coordinator import ButtplugCoordinator
    from custom_components.lovense_wevibe.text import parse_pattern_sequence

    hass = HomeAssistant()
    device = ble_env.ButtplugDevice(hass, "AA:BB:CC:DD:EE:FF")
    device._apply_definition("P")  # Edge: two vibrators
    coordinator = ButtplugCoordinator(hass, device)
    hass.data = {DATA_KEY: {"e1": {"device": device, "coordinator": coordinator}}}
    entry = SimpleNamespace(entry_id="e1")

    add_entities, entities = _collector()
    await platform.async_setup_entry(hass, entry, add_entities)
    assert [entity.name for entity in entities] == ["pattern_sequence"]

    entity = entities[0]
    await entity.async_set_value("5, 0, 10")
    assert device.custom_pattern_levels == [5, 0, 10]
    assert entity.native_value == "5, 0, 10"
    assert parse_pattern_sequence(" 3 , 7 ") == [3, 7]
    for bad in ("abc", "25", "1,,2"):
        try:
            parse_pattern_sequence(bad)
        except ValueError:
            continue
        raise AssertionError(f"expected ValueError for {bad!r}")


async def test_number_defaults_and_stop_reset(ble_env):
    """Sliders default to 0 (no dashes, rotation not stuck at -20) and reset on stop."""
    from homeassistant.components.number import NumberEntityDescription

    from custom_components.lovense_wevibe.coordinator import ButtplugCoordinator
    from custom_components.lovense_wevibe.number import ButtplugNumber

    device = ble_env.ButtplugDevice(None, "AA:BB:CC:DD:EE:FF", "LVS-Nora")
    device._apply_definition("C")
    coordinator = ButtplugCoordinator(None, device)

    rotation = ButtplugNumber(
        coordinator,
        device,
        {"type": "rotate", "index": 1, "range": [-20, 20]},
        NumberEntityDescription(key="rotate_1", translation_key="rotation"),
    )
    assert rotation.native_value == 0  # not -20, not None
    await rotation.async_added_to_hass()
    rotation._current = 12.0
    await device.async_stop_all()
    assert rotation.native_value == 0
    await rotation.async_will_remove_from_hass()


async def test_pattern_param_defaults(ble_env):
    from homeassistant.components.number import NumberEntityDescription

    from custom_components.lovense_wevibe.coordinator import ButtplugCoordinator
    from custom_components.lovense_wevibe.number import ButtplugPatternNumber

    device = ble_env.ButtplugDevice(None, "AA:BB:CC:DD:EE:FF", "LVS-Nora")
    device._apply_definition("C")
    coordinator = ButtplugCoordinator(None, device)

    intensity = ButtplugPatternNumber(
        coordinator,
        device,
        NumberEntityDescription(key="pattern_intensity", translation_key="pattern_intensity"),
        "pattern_intensity",
    )
    speed = ButtplugPatternNumber(
        coordinator,
        device,
        NumberEntityDescription(key="pattern_speed", translation_key="pattern_speed"),
        "pattern_speed",
    )
    smoothness = ButtplugPatternNumber(
        coordinator,
        device,
        NumberEntityDescription(key="pattern_smoothness", translation_key="pattern_smoothness"),
        "pattern_smoothness",
    )
    assert intensity.native_value == 10
    assert speed.native_value == 1.0
    assert smoothness.native_value == 50


async def test_media_player_platform(ble_env):
    """The pattern player exposes play/pause/stop, volume and the library."""
    import asyncio
    from types import SimpleNamespace

    from homeassistant.core import HomeAssistant

    from custom_components.lovense_wevibe import media_player as platform
    from custom_components.lovense_wevibe.const import DATA_KEY
    from custom_components.lovense_wevibe.coordinator import ButtplugCoordinator

    hass = HomeAssistant()
    hass.loop = asyncio.get_running_loop()
    device = ble_env.ButtplugDevice(hass, "AA:BB:CC:DD:EE:FF", "LVS-Nora")
    device._apply_definition("C")
    device.set_presets(
        [
            {"name": "Preset 1", "levels": [5, 0, 10]},
            {"name": "Preset 2", "levels": [2, 2]},
        ]
    )
    coordinator = ButtplugCoordinator(hass, device)
    hass.data = {DATA_KEY: {"e1": {"device": device, "coordinator": coordinator}}}
    entry = SimpleNamespace(entry_id="e1")

    add_entities, entities = _collector()
    await platform.async_setup_entry(hass, entry, add_entities)
    assert [entity.name for entity in entities] == ["pattern_player"]
    player = entities[0]
    await player.async_added_to_hass()
    assert player.state == "off"
    assert player.volume_level == 1.0  # power scale default

    # play built-in mode
    await player.async_media_play()
    assert player.state == "playing"
    assert device.pattern_mode == "wave"

    # pause / resume
    await player.async_media_pause()
    assert player.state == "paused"
    assert device.pattern_paused is True
    await player.async_media_play()
    assert device.pattern_paused is False

    # stop
    await player.async_media_stop()
    assert device.pattern_mode == "off"
    assert player.state == "off"

    # power button -> power off
    calls: list[str] = []

    async def fake_power_off():
        calls.append("off")

    device.async_power_off = fake_power_off
    await player.async_turn_off()
    assert calls == ["off"]

    # browse library lists presets + modes
    library = await player.async_browse_media(None, None)
    titles = [child.title for child in library.children]
    assert "Preset: Preset 1" in titles
    assert "Wave" in titles

    # play a preset from the library
    await player.async_play_media("music", "Preset 2")
    assert device.pattern_mode == "custom"
    assert device.custom_pattern_levels == [2, 2]
    assert player.media_title == "Preset 2"
    assert player.media_duration == 2.0  # 2 steps * 1s

    # next/previous preset
    await player.async_media_next_track()
    assert player.media_title == "Preset 1"
    await player.async_media_previous_track()
    assert player.media_title == "Preset 2"

    # volume -> global power scale (all outputs)
    await player.async_set_volume_level(0.75)
    assert device.power_scale == 0.75
    assert player.volume_level == 0.75
    await player.async_set_volume_level(1.0)


