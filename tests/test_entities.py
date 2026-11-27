"""Entities, actions, presets and diagnostics on top of a connected toy."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.const import EVENT_HOMEASSISTANT_STOP, STATE_IDLE, STATE_PLAYING
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)

from custom_components.lovense_wevibe.const import DOMAIN
from custom_components.lovense_wevibe.storage import get_preset_store

from .conftest import LOVENSE_ADDRESS, NORA, FakeRadio, setup_toy, wait_for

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
    await wait_for(lambda: client.writes[-1] == b"Vibrate:9;")
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=1))
    await hass.async_block_till_done()
    assert client.writes[-1] == b"Vibrate:9;"
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=2, seconds=1))
    await hass.async_block_till_done()
    assert client.writes[-1] == b"Vibrate:0;"
    assert entry.runtime_data.toy.requested_level("vibrate", 0) == 0


async def test_play_sequence_and_validation(hass: HomeAssistant, radio: FakeRadio) -> None:
    await setup_toy(hass, radio)
    client = radio.client(LOVENSE_ADDRESS)
    device_id = _device_id(hass)
    await hass.services.async_call(
        DOMAIN,
        "play_sequence",
        {"device_id": device_id, "pattern": "3,6", "step_time": 0.1},
        blocking=True,
    )
    await wait_for(lambda: b"Vibrate:6;" in client.writes)
    await wait_for(lambda: client.writes[-1] == b"Vibrate:0;")

    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            DOMAIN, "play_sequence", {"device_id": device_id, "pattern": "5,99"}, blocking=True
        )
    assert err.value.translation_key == "invalid_pattern"
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(DOMAIN, "stop", {"device_id": "nope"}, blocking=True)
    assert err.value.translation_key == "device_not_found"


async def test_media_player_patterns(hass: HomeAssistant, radio: FakeRadio) -> None:
    entry = await setup_toy(hass, radio, NORA, model_key="A", adv_name="LVS-Nora")
    client = radio.client(LOVENSE_ADDRESS)
    player_entity = "media_player.lovense_nora_patterns"
    entry.runtime_data.player.async_set_speed(0.2)
    await hass.services.async_call(
        "media_player",
        "play_media",
        {
            "entity_id": player_entity,
            "media_content_type": "music",
            "media_content_id": "mode:pulse",
        },
        blocking=True,
    )
    assert hass.states.get(player_entity).state == STATE_PLAYING
    assert hass.states.get(player_entity).attributes["media_title"] == "Pulse"
    await wait_for(
        lambda: any(w.startswith(b"Vibrate:") and w != b"Vibrate:0;" for w in client.writes)
    )

    # volume scales every output; pause zeroes, stop ends playback
    await hass.services.async_call(
        "media_player",
        "volume_set",
        {"entity_id": player_entity, "volume_level": 0.5},
        blocking=True,
    )
    assert entry.runtime_data.toy.power_scale == 0.5
    await hass.services.async_call(
        "media_player", "media_stop", {"entity_id": player_entity}, blocking=True
    )
    assert hass.states.get(player_entity).state == STATE_IDLE
    assert client.writes[-2:] == [b"Vibrate:0;", b"Rotate:0;"]


async def test_presets_saved_and_browsable(hass: HomeAssistant, radio: FakeRadio) -> None:
    entry = await setup_toy(hass, radio)
    await hass.services.async_call(
        "text", "set_value", {"entity_id": SEQUENCE, "value": "5,10,0"}, blocking=True
    )
    await hass.services.async_call(
        "button", "press", {"entity_id": "button.lovense_lush_save_preset"}, blocking=True
    )
    assert get_preset_store(hass).presets(entry.entry_id) == [
        {"name": "Preset 1", "levels": [5, 10, 0]}
    ]
    entity = hass.data["entity_components"]["media_player"].get_entity(PLAYER)
    browse = await entity.async_browse_media()
    assert browse.children[0].media_content_id == "preset:Preset 1"

    with pytest.raises(ValueError, match="pattern"):  # the entity's regex rejects it
        await hass.services.async_call(
            "text", "set_value", {"entity_id": SEQUENCE, "value": "5,x"}, blocking=True
        )
    with pytest.raises(ServiceValidationError):  # out of range
        await hass.services.async_call(
            "text", "set_value", {"entity_id": SEQUENCE, "value": "5,30"}, blocking=True
        )

    # presets survive a reload; removing the entry drops them
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.player.preset_names() == ["Preset 1"]
    await hass.config_entries.async_remove(entry.entry_id)
    assert get_preset_store(hass).presets(entry.entry_id) == []


async def test_pattern_settings_restore(hass: HomeAssistant, radio: FakeRadio) -> None:
    entry = await setup_toy(hass, radio)
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": "number.lovense_lush_pattern_intensity", "value": 17},
        blocking=True,
    )
    assert entry.runtime_data.player.intensity == 17
    # settings stay editable while the toy is off
    radio.present.discard(LOVENSE_ADDRESS)
    radio.client(LOVENSE_ADDRESS).drop()
    await hass.async_block_till_done()
    assert hass.states.get("number.lovense_lush_pattern_intensity").state == "17.0"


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
    data = await get_diagnostics_for_config_entry(hass, hass_client, entry)
    text = str(data)
    assert LOVENSE_ADDRESS not in text
    assert data["toy"]["model_key"] == "S"
    assert data["toy"]["connected"] is True
    assert data["toy"]["gatt_history"]
