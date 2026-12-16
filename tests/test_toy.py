"""Toy lifecycle: setup without the toy, connect, outputs, disconnect."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import timedelta
from unittest.mock import patch

from bleak_retry_connector import BleakOutOfConnectionSlotsError
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import (
    device_registry as dr,
    entity_registry as er,
    issue_registry as ir,
)
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.lovense_wevibe import toy as toy_module
from custom_components.lovense_wevibe.const import CONF_MODEL_KEY, DOMAIN
from custom_components.lovense_wevibe.toy import parse_motion

from .conftest import (
    EDGE,
    GEMINI,
    LOVENSE_ADDRESS,
    LUSH,
    MAX,
    NORA,
    SPINEL,
    FakeRadio,
    setup_toy,
    toy_entry,
    wait_for,
)

VIBRATION = "number.lovense_lush_vibration"
CONNECTED = "binary_sensor.lovense_lush_connected"
BATTERY = "sensor.lovense_lush_battery"


async def test_setup_without_toy_creates_entities(hass: HomeAssistant, radio: FakeRadio) -> None:
    """Setup never waits for the toy: entities exist and are unavailable."""
    entry = await setup_toy(hass, radio, connect=False)
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get(VIBRATION).state == STATE_UNAVAILABLE
    assert hass.states.get(CONNECTED).state == STATE_OFF
    assert radio.connect_attempts == 0


async def test_advertisement_connects(hass: HomeAssistant, radio: FakeRadio) -> None:
    entry = await setup_toy(hass, radio, connect=False)
    radio.advertise(LOVENSE_ADDRESS)
    await wait_for(lambda: entry.runtime_data.toy.connected)
    await hass.async_block_till_done()
    assert hass.states.get(CONNECTED).state == STATE_ON
    assert hass.states.get(VIBRATION).state == "0.0"
    client = radio.client(LOVENSE_ADDRESS)
    # identification, then a stop to start from a known state
    assert client.writes[0] == b"DeviceType;"
    assert b"Vibrate:0;" in client.writes
    await wait_for(lambda: hass.states.get(BATTERY).state == "85")


async def test_slider_writes_and_caps(hass: HomeAssistant, radio: FakeRadio) -> None:
    entry = await setup_toy(hass, radio, options={"max_level": 12})
    client = radio.client(LOVENSE_ADDRESS)
    state = hass.states.get(VIBRATION)
    assert state.attributes["max"] == 12
    await hass.services.async_call(
        "number", "set_value", {"entity_id": VIBRATION, "value": 7}, blocking=True
    )
    await wait_for(lambda: client.writes[-1] == b"Vibrate:7;")
    assert hass.states.get(VIBRATION).state == "7.0"
    # values above the cap are clamped
    entry.runtime_data.toy.async_set_level("vibrate", 0, 20)
    await wait_for(lambda: client.writes[-1] == b"Vibrate:12;")


async def test_rapid_commands_coalesce(hass: HomeAssistant, radio: FakeRadio) -> None:
    """A burst of values sends far fewer packets and always ends on the last one."""
    entry = await setup_toy(hass, radio)
    toy = entry.runtime_data.toy
    client = radio.client(LOVENSE_ADDRESS)
    before = len(client.writes)
    for level in range(1, 21):
        toy.async_set_level("vibrate", 0, level)
        await asyncio.sleep(0.005)
    await wait_for(lambda: client.writes[-1] == b"Vibrate:20;")
    sent = [w for w in client.writes[before:] if w.startswith(b"Vibrate")]
    assert len(sent) < 10


async def test_dual_motor_command_format(hass: HomeAssistant, radio: FakeRadio) -> None:
    entry = await setup_toy(hass, radio, EDGE, model_key="P", adv_name="LVS-Edge2")
    client = radio.client(LOVENSE_ADDRESS)
    entry.runtime_data.toy.async_set_level("vibrate", 1, 9)
    await wait_for(lambda: client.writes[-1] == b"Vibrate2:9;")


async def test_disconnect_resets_and_reconnects(hass: HomeAssistant, radio: FakeRadio) -> None:
    entry = await setup_toy(hass, radio)
    toy = entry.runtime_data.toy
    player = entry.runtime_data.player
    toy.async_set_level("vibrate", 0, 10)
    player.async_play(player.library.items("generated")[0])
    radio.client(LOVENSE_ADDRESS).drop()
    await hass.async_block_till_done()
    # nothing is assumed to keep running after a link loss
    assert not player.playing
    assert toy.requested_level("vibrate", 0) == 0
    # and the toy reconnects on its own, without resuming anything
    await wait_for(lambda: toy.connected)
    assert len(radio.clients) == 2
    assert not player.playing


async def test_switched_off_toy_is_not_hammered_and_returns_quietly(
    hass: HomeAssistant, radio: FakeRadio
) -> None:
    """Off: no attempts. Back on with an unchanged advertisement: found by polling."""
    entry = await setup_toy(hass, radio)
    toy = entry.runtime_data.toy
    attempts = radio.connect_attempts
    radio.silent.add(LOVENSE_ADDRESS)
    radio.client(LOVENSE_ADDRESS).drop()
    for _ in range(3):
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=10))
        await hass.async_block_till_done()
    assert radio.connect_attempts == attempts
    assert not toy.connected
    # switched on again: HA records the advertisement but does not call back
    radio.silent.discard(LOVENSE_ADDRESS)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=3))
    await wait_for(lambda: toy.connected)
    assert radio.connect_attempts == attempts + 1


async def test_no_duplicate_session_tasks(hass: HomeAssistant, radio: FakeRadio) -> None:
    """Fast reconnects must not stack keepalive loops."""
    entry = await setup_toy(hass, radio)
    toy = entry.runtime_data.toy
    for _ in range(3):
        radio.client(LOVENSE_ADDRESS).drop()
        await hass.async_block_till_done()
        await wait_for(lambda: toy.connected)
    maintenance = [t for t in toy._session_tasks if "maintenance" in t.get_name()]
    assert len(maintenance) == 1


async def test_unresponsive_toy_is_dropped(hass: HomeAssistant, radio: FakeRadio) -> None:
    with (
        patch("custom_components.lovense_wevibe.toy.REQUEST_TIMEOUT", 0.05),
        patch("custom_components.lovense_wevibe.toy.BATTERY_INTERVAL", 0.01),
        patch("custom_components.lovense_wevibe.toy.PING_INTERVAL", 0.01),
    ):
        entry = await setup_toy(hass, radio)
        first = radio.client(LOVENSE_ADDRESS)
        first.profile.replies = False
        await wait_for(lambda: not first.connected)
        first.profile.replies = True
        await wait_for(lambda: entry.runtime_data.toy.connected)


async def test_offline_command_raises(hass: HomeAssistant, radio: FakeRadio) -> None:
    await setup_toy(hass, radio, connect=False)
    hass.states.async_set(VIBRATION, "0")  # bypass availability check of the UI
    entity = hass.data["entity_components"]["number"].get_entity(VIBRATION)
    with pytest.raises(HomeAssistantError):
        await entity.async_set_native_value(5)


async def test_identification_updates_model(hass: HomeAssistant, radio: FakeRadio) -> None:
    """A different identified model is stored and the entry reloads."""
    radio.add(LOVENSE_ADDRESS, NORA)
    entry = toy_entry(model_key=None, adv_name="LVS-Nora")
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await wait_for(lambda: entry.data[CONF_MODEL_KEY] == "A")
    await hass.async_block_till_done()
    await wait_for(lambda: entry.state is ConfigEntryState.LOADED)
    registry = er.async_get(hass)
    assert registry.async_get_entity_id("number", DOMAIN, f"{LOVENSE_ADDRESS}_rotate_1")


async def test_retry_backoff_and_slot_issue(hass: HomeAssistant, radio: FakeRadio) -> None:
    profile = replace(LUSH, fail_connect=BleakOutOfConnectionSlotsError("full"))
    entry = await setup_toy(hass, radio, profile, connect=False)
    radio.advertise(LOVENSE_ADDRESS)
    await wait_for(lambda: radio.connect_attempts == 1)
    await hass.async_block_till_done()
    issues = ir.async_get(hass)
    assert issues.async_get_issue(DOMAIN, f"no_connection_slots_{LOVENSE_ADDRESS}")
    # an advertisement inside the backoff window does not hammer the proxy
    radio.advertise(LOVENSE_ADDRESS)
    await hass.async_block_till_done()
    assert radio.connect_attempts == 1
    # the retry timer fires after the backoff; success clears the issue
    radio.profiles[LOVENSE_ADDRESS].fail_connect = None
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=3))
    await wait_for(lambda: entry.runtime_data.toy.connected)
    assert not issues.async_get_issue(DOMAIN, f"no_connection_slots_{LOVENSE_ADDRESS}")


async def test_unload_stops_outputs(hass: HomeAssistant, radio: FakeRadio) -> None:
    entry = await setup_toy(hass, radio)
    client = radio.client(LOVENSE_ADDRESS)
    entry.runtime_data.toy.async_set_level("vibrate", 0, 10)
    await wait_for(lambda: client.writes[-1] == b"Vibrate:10;")
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert client.writes[-1] == b"Vibrate:0;"
    assert not client.connected
    assert LOVENSE_ADDRESS not in radio.callbacks


async def test_perceptual_output_curve(hass: HomeAssistant, radio: FakeRadio) -> None:
    """Non-zero levels start at the start level; volume no longer switches off."""
    entry = await setup_toy(hass, radio)
    toy = entry.runtime_data.toy
    client = radio.client(LOVENSE_ADDRESS)
    start = "number.lovense_lush_start_level"
    assert float(hass.states.get(start).state) == 0  # tests run without the curve
    await hass.services.async_call(
        "number", "set_value", {"entity_id": start, "value": 15}, blocking=True
    )
    toy.async_apply_output("vibrate", 0, 1)  # 5 % of the range
    await wait_for(lambda: client.writes[-1] == b"Vibrate:4;")  # 15 % + 85 % x 5 %
    toy.async_apply_output("vibrate", 0, 20)
    await wait_for(lambda: client.writes[-1] == b"Vibrate:20;")
    toy.async_apply_output("vibrate", 0, 0)
    await wait_for(lambda: client.writes[-1] == b"Vibrate:0;")
    # a low volume is still felt: 10 % volume of half power -> 15 % + 85 % x 5 %
    toy.async_set_power_scale(0.1)
    toy.async_apply_output("vibrate", 0, 10)
    await wait_for(lambda: client.writes[-1] == b"Vibrate:4;")


async def test_max_level_is_a_share_of_each_range(hass: HomeAssistant, radio: FakeRadio) -> None:
    """Max level 10 of 20 = half of the air pump's 0-3 and of a We-Vibe's 0-15."""
    entry = await setup_toy(
        hass, radio, MAX, model_key="B", adv_name="LVS-Max", options={"max_level": 10}
    )
    toy = entry.runtime_data.toy
    assert toy.user_range("vibrate", 0) == (0, 10)
    assert toy.user_range("constrict", 1) == (0, 2)  # 1.5 rounds to 2
    toy.max_level = 1
    assert toy.user_range("constrict", 1) == (0, 1)  # never below one step
    toy.max_level = 0
    assert toy.user_range("constrict", 1) == (0, 0)


async def test_air_pump_gets_time(hass: HomeAssistant, radio: FakeRadio) -> None:
    """Air levels change at most every SLOW_OUTPUT_INTERVAL; off goes out at once."""
    entry = await setup_toy(hass, radio, MAX, model_key="B", adv_name="LVS-Max")
    toy = entry.runtime_data.toy
    client = radio.client(LOVENSE_ADDRESS)
    with patch.dict(toy_module.SLOW_OUTPUT_INTERVAL, {"constrict": 0.4}):
        toy.async_apply_output("constrict", 1, 1)
        await wait_for(lambda: client.writes[-1] == b"Air:Level:1;")
        toy.async_apply_output("constrict", 1, 2)
        toy.async_apply_output("vibrate", 0, 5)  # other outputs are not held back
        await wait_for(lambda: client.writes[-1] == b"Vibrate:5;")
        assert b"Air:Level:2;" not in client.writes
        toy.async_apply_output("constrict", 1, 3)  # the latest value wins
        await wait_for(lambda: client.writes[-1] == b"Air:Level:3;", timeout=1)
        assert b"Air:Level:2;" not in client.writes
        toy.async_apply_output("constrict", 1, 0)
        await wait_for(lambda: client.writes[-1] == b"Air:Level:0;", timeout=0.2)


async def test_probe_motion(hass: HomeAssistant, radio: FakeRadio) -> None:
    profile = replace(LUSH, motion=True)
    await setup_toy(hass, radio, profile)
    device = next(iter(dr.async_get(hass).devices))
    result = await hass.services.async_call(
        DOMAIN,
        "probe_motion",
        {"device_id": device.id, "seconds": 2},
        blocking=True,
        return_response=True,
    )
    (report,) = result["toys"].values()
    assert report["motion_readings"] == 3
    assert report["samples"][0] == {"raw": "G00008312ED00", "xyz": [0, 0x1283, 0xED]}
    client = radio.client(LOVENSE_ADDRESS)
    assert b"StartMove:1;" in client.writes
    assert b"StopMove:1;" in client.writes
    assert parse_motion("GEF008312ED00;") == [0x00EF, 0x1283, 0x00ED]


async def test_battery_zero_after_waking_is_asked_again(
    hass: HomeAssistant, radio: FakeRadio, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Some toys answer 0% right after connecting: the sensor waits for a real reading."""
    monkeypatch.setattr(toy_module, "BATTERY_RETRY", 0.0)  # ask again at once (1 s apart)
    profile = replace(LUSH, battery_first=[0, 0], battery=100)
    entry = await setup_toy(hass, radio, profile)
    toy = entry.runtime_data.toy
    assert toy.battery is None  # a 0 is not believed at once
    await wait_for(lambda: toy.battery == 100, timeout=6)
    assert radio.client(LOVENSE_ADDRESS).writes.count(b"Battery;") == 3


async def test_indicator_light(hass: HomeAssistant, radio: FakeRadio) -> None:
    """The toy's indicator LED: read at connect, switched on and off."""
    entry = await setup_toy(hass, radio)
    client = radio.client(LOVENSE_ADDRESS)
    toy = entry.runtime_data.toy
    await wait_for(lambda: toy.settings.get("light_indicator") is True)
    entity_id = "switch.lovense_lush_indicator_light"
    assert hass.states.get(entity_id).state == "on"
    await hass.services.async_call("switch", "turn_off", {"entity_id": entity_id}, blocking=True)
    assert client.writes[-1] == b"Light:off;"
    assert hass.states.get(entity_id).state == "off"


async def test_indicator_light_unanswered(hass: HomeAssistant, radio: FakeRadio) -> None:
    """A toy that does not answer about its light leaves the switch unavailable."""
    await setup_toy(hass, radio, replace(LUSH, light=None))
    await hass.async_block_till_done()
    assert hass.states.get("switch.lovense_lush_indicator_light").state == "unavailable"


async def test_gemini_light_colour(hass: HomeAssistant, radio: FakeRadio) -> None:
    """Gemini's LED colour: read at connect, chosen from red, green and blue."""
    entry = await setup_toy(hass, radio, GEMINI, model_key="N", adv_name="LVS-Gemini")
    client = radio.client(LOVENSE_ADDRESS)
    toy = entry.runtime_data.toy
    await wait_for(lambda: toy.settings.get("light_color") == "red")
    await hass.async_block_till_done()
    entity_id = "select.lovense_gemini_light_colour"
    state = hass.states.get(entity_id)
    assert state.state == "red"
    assert state.attributes["options"] == ["red", "green", "blue"]
    await hass.services.async_call(
        "select", "select_option", {"entity_id": entity_id, "option": "green"}, blocking=True
    )
    assert client.writes[-1] == b"SetColor:2;"
    assert hass.states.get(entity_id).state == "green"


async def test_colour_only_where_the_toy_has_it(hass: HomeAssistant, radio: FakeRadio) -> None:
    await setup_toy(hass, radio)
    await hass.async_block_till_done()
    assert not [s for s in hass.states.async_entity_ids("select") if "colour" in s]
    assert not [s for s in hass.states.async_entity_ids("switch") if "heating" in s]


async def test_spinel_heating(hass: HomeAssistant, radio: FakeRadio) -> None:
    """Heating: read at connect, switched, reported by the toy, off on Stop all."""
    entry = await setup_toy(hass, radio, SPINEL, model_key="WD", adv_name="LVS-Spinel")
    client = radio.client(LOVENSE_ADDRESS)
    toy = entry.runtime_data.toy
    await wait_for(lambda: toy.settings.get("heating") is False)
    await hass.async_block_till_done()
    entity_id = "switch.lovense_spinel_heating"
    assert hass.states.get(entity_id).state == "off"
    await hass.services.async_call("switch", "turn_on", {"entity_id": entity_id}, blocking=True)
    assert client.writes[-1] == b"Heat:1;"
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == "on"
    # the toy reports a change on its own (e.g. the attachment was swapped)
    client.push(b"HeatS:2:0;")
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == "off"
    client.push(b"HeatS:1:1;")
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == "on"
    # a panic leaves nothing warming up
    await toy.async_stop_all()
    assert b"Heat:0;" in client.writes[-3:]
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == "off"


async def test_spinel_turbo(hass: HomeAssistant, radio: FakeRadio) -> None:
    """Turbo: on until the toy ends it by itself; its duration is a select."""
    entry = await setup_toy(hass, radio, SPINEL, model_key="WD", adv_name="LVS-Spinel")
    client = radio.client(LOVENSE_ADDRESS)
    toy = entry.runtime_data.toy
    await wait_for(lambda: toy.settings.get("turbo_time") == "15")  # 1 s rounds to 15
    await hass.async_block_till_done()
    duration = "select.lovense_spinel_turbo_duration"
    assert hass.states.get(duration).state == "15"
    await hass.services.async_call(
        "select", "select_option", {"entity_id": duration, "option": "45"}, blocking=True
    )
    assert client.writes[-1] == b"BurstTime:45;"
    turbo = "switch.lovense_spinel_turbo"
    assert hass.states.get(turbo).state == "off"
    await hass.services.async_call("switch", "turn_on", {"entity_id": turbo}, blocking=True)
    assert client.writes[-1] == b"BurstMode:1;"
    await asyncio.sleep(0.4)  # the unterminated "BurstMode:2:1" is taken as it is
    assert toy.settings["turbo"] is True
    assert ("rx", "BurstMode:2:1") in [(d, p) for _, d, p in toy.history]
    # the toy ends the burst by itself, again without a ';'
    client.push(b"BurstMode:0:0")
    await wait_for(lambda: toy.settings["turbo"] is False)
    await hass.async_block_till_done()
    assert hass.states.get(turbo).state == "off"


async def test_unterminated_reply_does_not_swallow_the_next(
    hass: HomeAssistant, radio: FakeRadio
) -> None:
    entry = await setup_toy(hass, radio, SPINEL, model_key="WD", adv_name="LVS-Spinel")
    client = radio.client(LOVENSE_ADDRESS)
    toy = entry.runtime_data.toy
    await wait_for(lambda: "heating" in toy.settings)
    client.push(b"BurstMode:2:1")
    await asyncio.sleep(0.4)
    client.push(b"HeatS:1:1;")
    await wait_for(lambda: toy.settings.get("heating") is True)
    assert toy.settings["turbo"] is True
