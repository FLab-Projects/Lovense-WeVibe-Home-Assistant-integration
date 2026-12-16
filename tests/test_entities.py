"""Entities, actions, presets and diagnostics on top of a connected toy."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import patch

from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)

from custom_components.lovense_wevibe.const import DOMAIN

from .conftest import LOVENSE_ADDRESS, FakeRadio, setup_toy, wait_for

PLAYER = "media_player.lovense_lush_patterns"
SEQUENCE = "text.lovense_lush_pattern_sequence"


def _device(hass: HomeAssistant) -> dr.DeviceEntry:
    (device,) = dr.async_get(hass).async_get_devices(
        connections={(dr.CONNECTION_BLUETOOTH, LOVENSE_ADDRESS)}
    )
    return device


def _device_id(hass: HomeAssistant) -> str:
    return _device(hass).id


async def test_device_registry(hass: HomeAssistant, radio: FakeRadio) -> None:
    await setup_toy(hass, radio)
    device = _device(hass)
    assert device.manufacturer == "Lovense"
    assert device.model == "Lovense Lush"
    assert device.model_id == "S"
    assert device.sw_version == "11"


async def test_stop_action_and_button(hass: HomeAssistant, radio: FakeRadio) -> None:
    entry = await setup_toy(hass, radio)
    client = radio.client(LOVENSE_ADDRESS)
    toy = entry.runtime_data.toy
    toy.async_set_level("vibrate", 0, 10)
    await wait_for(lambda: client.writes[-1] == b"Vibrate:10;")
    await hass.services.async_call(DOMAIN, "stop", {"device_id": _device_id(hass)}, blocking=True)
    assert client.writes[-1] == b"Vibrate:0;"
    toy.async_set_level("vibrate", 0, 4)
    await hass.services.async_call(
        "button", "press", {"entity_id": "button.lovense_lush_stop"}, blocking=True
    )
    assert client.writes[-1] == b"Vibrate:0;"
    assert hass.states.get("number.lovense_lush_vibration").state == "0.0"


async def test_vibrate_for_stops_on_time(hass: HomeAssistant, radio: FakeRadio) -> None:
    entry = await setup_toy(hass, radio)
    client = radio.client(LOVENSE_ADDRESS)
    await hass.services.async_call(
        DOMAIN,
        "vibrate_for",
        {"device_id": _device_id(hass), "level": 9, "minutes": 2},
        blocking=True,
    )

    def last_level() -> bytes:  # battery and light queries may come in between
        return [w for w in client.writes if w.startswith(b"Vibrate")][-1]

    await wait_for(lambda: last_level() == b"Vibrate:9;")
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=1))
    await hass.async_block_till_done()
    assert last_level() == b"Vibrate:9;"
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=2, seconds=1))
    await hass.async_block_till_done()
    assert last_level() == b"Vibrate:0;"
    assert entry.runtime_data.toy.requested_level("vibrate", 0) == 0


async def test_pattern_settings_restore(hass: HomeAssistant, radio: FakeRadio) -> None:
    entry = await setup_toy(hass, radio)
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": "number.lovense_lush_pattern_strength", "value": 70},
        blocking=True,
    )
    assert entry.runtime_data.player.intensity == 70
    # settings stay editable while the toy is off
    radio.present.discard(LOVENSE_ADDRESS)
    radio.client(LOVENSE_ADDRESS).drop()
    await hass.async_block_till_done()
    assert hass.states.get("number.lovense_lush_pattern_strength").state == "70.0"


async def test_home_assistant_stop_stops_toy(hass: HomeAssistant, radio: FakeRadio) -> None:
    entry = await setup_toy(hass, radio)
    client = radio.client(LOVENSE_ADDRESS)
    entry.runtime_data.toy.async_set_level("vibrate", 0, 12)
    await wait_for(lambda: client.writes[-1] == b"Vibrate:12;")
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)
    await hass.async_block_till_done()
    assert client.writes[-1] == b"Vibrate:0;"
    assert not client.connected


async def test_diagnostics_redacts_addresses(
    hass: HomeAssistant, radio: FakeRadio, hass_client
) -> None:
    entry = await setup_toy(hass, radio)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=1))
    with patch("custom_components.lovense_wevibe.toy.IDENTIFY_TIMEOUT", 0.05):
        data = await get_diagnostics_for_config_entry(hass, hass_client, entry)
    text = str(data)
    assert LOVENSE_ADDRESS not in text
    assert data["toy"]["model_key"] == "S"
    assert data["toy"]["connected"] is True
    assert data["toy"]["gatt_history"]
    # raw answers to the read-only questions
    assert data["toy"]["replies"]["DeviceType;"].startswith("S:")
    assert data["toy"]["replies"]["GetLight;"] == "Light:1"
    assert "GetPatten;" in data["toy"]["replies"]
