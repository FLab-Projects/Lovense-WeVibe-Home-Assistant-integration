"""Pattern format v2, converters, library, player, actions and import."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import timedelta
import json
from unittest.mock import patch

from homeassistant.const import STATE_IDLE, STATE_PAUSED, STATE_PLAYING
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.lovense_wevibe import pattern_codec
from custom_components.lovense_wevibe.const import DOMAIN
from custom_components.lovense_wevibe.library import get_library
from custom_components.lovense_wevibe.pattern_model import (
    Keyframe,
    Pattern,
    PatternError,
    from_levels,
    sample,
    simplify,
)

from .conftest import GEMINI, LOVENSE_ADDRESS, NORA, FakeRadio, setup_toy, wait_for

PLAYER = "media_player.lovense_lush_patterns"
SELECT = "select.lovense_lush_pattern"
SEQUENCE = "text.lovense_lush_pattern_sequence"


def _device_id(hass: HomeAssistant) -> str:
    (device,) = dr.async_get(hass).async_get_devices(
        connections={(dr.CONNECTION_BLUETOOTH, LOVENSE_ADDRESS)}
    )
    return device.id


def _vibrate_levels(writes: list[bytes]) -> list[int]:
    return [int(w[8:-1]) for w in writes if w.startswith(b"Vibrate:")]


# -- model ---------------------------------------------------------------------------


def test_sampling_and_interpolation() -> None:
    frames = [Keyframe(0, 0.0), Keyframe(1000, 1.0), Keyframe(2000, 0.0, "step")]
    assert sample(frames, 500) == pytest.approx(0.5)
    assert sample(frames, 1500) == 1.0  # a step holds the previous value
    assert sample(frames, 5000) == 0.0
    eased = [Keyframe(0, 0.0), Keyframe(1000, 1.0, "ease")]
    assert sample(eased, 250) < 0.25


def test_pattern_validation_and_roundtrip() -> None:
    pattern = Pattern(
        name="  Test  ",
        tracks={"vibrate": [Keyframe(500, 2.0), Keyframe(0, -1.0)], "rotate": [Keyframe(0, -3)]},
    )
    assert pattern.name == "Test"
    assert [f.value for f in pattern.tracks["vibrate"]] == [0.0, 1.0]  # sorted and clamped
    assert pattern.tracks["rotate"][0].value == -1.0  # rotation is signed
    assert Pattern.from_dict(pattern.to_dict()).to_dict() == pattern.to_dict()
    for bad in (
        {"tracks": {}},
        {"tracks": {"laser": [[0, 1]]}},
        {"tracks": {"vibrate": [[0, "x"]]}},
        {"tracks": {"vibrate": [[0, 1, "bounce"]]}},
        {"format": "other", "tracks": {"vibrate": [[0, 1]]}},
    ):
        with pytest.raises(PatternError):
            Pattern.from_dict(bad)


def test_simplify_keeps_shape() -> None:
    frames = [Keyframe(t, t / 1000) for t in range(0, 1001, 10)]  # a straight line
    assert len(simplify(frames)) == 2
    bump = [Keyframe(0, 0), Keyframe(500, 1), Keyframe(1000, 0)]
    assert len(simplify(bump)) == 3


# -- converters ------------------------------------------------------------------------


def test_lovense_pattern_import_and_export() -> None:
    pattern = pattern_codec.parse("V:1;F:v,r;S:200#20;10;5;0")
    assert set(pattern.tracks) == {"vibrate", "rotate"}
    assert pattern.duration_ms == 800
    assert pattern.value_at("vibrate", 250) == 0.5
    exported = pattern_codec.to_lovense(pattern)
    assert exported["rule"].startswith("V:1;F:r,v;S:")
    again = pattern_codec.from_lovense(exported["rule"] + exported["strength"])
    assert again.value_at("vibrate", 0) == 1.0
    # JSON form of the Lovense API
    assert (
        pattern_codec.parse(json.dumps({"rule": "V:1;F:v;S:100#", "strength": "20;0"})).peak() == 1
    )


def test_lovense_v2_import() -> None:
    data = {"actions": [{"ts": 0, "pos": 0}, {"ts": 1000, "pos": 100}]}
    pattern = pattern_codec.parse(json.dumps(data))
    assert pattern.value_at("vibrate", 500) == pytest.approx(0.5)


def test_funscript_speed_and_position() -> None:
    script = {"actions": [{"at": 1000, "pos": 0}, {"at": 1250, "pos": 100}, {"at": 3250, "pos": 0}]}
    speed = pattern_codec.parse(json.dumps(script), filename="clip.funscript")
    assert speed.value_at("vibrate", 100) == pytest.approx(1.0, abs=0.05)  # fast stroke
    assert speed.value_at("vibrate", 2000) < 0.2  # slow stroke
    assert not speed.loop
    position = pattern_codec.parse(json.dumps(script), funscript_mode="position")
    assert position.value_at("vibrate", 250) == pytest.approx(1.0)
    twist = pattern_codec.parse(json.dumps(script), filename="clip.twist.funscript")
    assert set(twist.tracks) == {"rotate"}
    assert twist.value_at("rotate", 0) == -1.0
    exported = pattern_codec.to_funscript(position)
    assert exported["actions"][0] == {"at": 0, "pos": 0}


def test_csv_sequence_and_share_code() -> None:
    csv_pattern = pattern_codec.parse("time,level\n0,0\n500,50\n1000,100")
    assert csv_pattern.value_at("vibrate", 750) == pytest.approx(0.75)
    one_column = pattern_codec.parse("0\n10\n20", step_ms=100)
    assert one_column.duration_ms == 200
    sequence = pattern_codec.parse("5,10,20")
    assert sequence.value_at("vibrate", 1200) == 1.0
    code = pattern_codec.encode_share_code(csv_pattern)
    assert code.startswith("LWP1:")
    assert pattern_codec.parse(code).to_dict() == csv_pattern.to_dict()
    for bad in ("", "hello world", "LWP1:garbage", '{"actions": []}', "5,99"):
        with pytest.raises(PatternError):
            pattern_codec.parse(bad)


def test_generators_are_valid() -> None:
    for kind in pattern_codec.GENERATORS:
        pattern = pattern_codec.generate(kind, seed=1)
        assert pattern.duration_ms >= 1000
        assert 0 < pattern.peak() <= 1
    assert (
        pattern_codec.generate("random", 1).to_dict()
        != pattern_codec.generate("random", 2).to_dict()
    )


# -- library ---------------------------------------------------------------------------


async def test_library_contents_and_translations(hass: HomeAssistant, radio: FakeRadio) -> None:
    hass.config.language = "ru"
    await setup_toy(hass, radio)
    library = get_library(hass)
    generated = [item.name for item in library.items("generated")]
    assert generated == ["Волна", "Пульс", "Пила", "Случайный"]
    pack = library.items("pack")
    assert len(pack) == 100
    assert pack[0].name == "Волна 01"
    assert library.find("волна 01") is pack[0]


async def test_library_saves_and_migrates(
    hass: HomeAssistant, radio: FakeRadio, hass_storage
) -> None:
    hass_storage[f"{DOMAIN}.presets"] = {
        "version": 1,
        "key": f"{DOMAIN}.presets",
        "data": {"presets": {"entry": [{"name": "Old one", "levels": [5, 10]}]}},
    }
    with patch("custom_components.lovense_wevibe.library.SAVE_DELAY", 0):
        await setup_toy(hass, radio)
    library = get_library(hass)
    migrated = library.find("Old one")
    assert migrated is not None
    assert migrated.editable
    assert f"{DOMAIN}.presets" not in hass_storage

    with patch("custom_components.lovense_wevibe.library.SAVE_DELAY", 0):
        item = library.async_save(from_levels([1, 2], 500, name="Wave"))
    assert item.name == "Wave (2)"  # names stay unique across the library
    await asyncio.sleep(0.05)
    await hass.async_block_till_done()
    saved = hass_storage[f"{DOMAIN}.patterns"]["data"]["patterns"]
    assert set(saved) == {migrated.id, item.id}
    library.async_delete(item.id)
    with pytest.raises(KeyError):
        library.async_delete("generated:wave")


# -- player ----------------------------------------------------------------------------


async def test_select_plays_pattern(hass: HomeAssistant, radio: FakeRadio) -> None:
    await setup_toy(hass, radio)
    client = radio.client(LOVENSE_ADDRESS)
    assert "Pulse" in hass.states.get(SELECT).attributes["options"]
    await hass.services.async_call(
        "select", "select_option", {"entity_id": SELECT, "option": "Pulse"}, blocking=True
    )
    assert hass.states.get(SELECT).state == "Pulse"
    assert hass.states.get(PLAYER).state == STATE_PLAYING
    assert hass.states.get(PLAYER).attributes["media_title"] == "Pulse"
    await wait_for(lambda: b"Vibrate:20;" in client.writes)


async def test_player_modifiers_and_pause(hass: HomeAssistant, radio: FakeRadio) -> None:
    entry = await setup_toy(hass, radio, options={"max_level": 16})
    player = entry.runtime_data.player
    client = radio.client(LOVENSE_ADDRESS)
    player.async_set_intensity(50)
    player.async_play(from_levels([20], 500, name="Full"))
    # 50 % of a full-scale value, then the toy's own limit of 16
    await wait_for(lambda: b"Vibrate:8;" in client.writes)
    await hass.services.async_call(
        "media_player", "media_pause", {"entity_id": PLAYER}, blocking=True
    )
    assert hass.states.get(PLAYER).state == STATE_PAUSED
    await wait_for(lambda: client.writes[-1] == b"Vibrate:0;")
    await hass.services.async_call(
        "media_player", "media_play", {"entity_id": PLAYER}, blocking=True
    )
    await wait_for(lambda: client.writes[-1] == b"Vibrate:8;")
    # a slider takes over: playback stops and switches the pattern off
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": "number.lovense_lush_vibration", "value": 3},
        blocking=True,
    )
    assert hass.states.get(PLAYER).state == STATE_IDLE
    await wait_for(lambda: client.writes[-1] == b"Vibrate:3;")


async def test_tracks_drive_matching_outputs(hass: HomeAssistant, radio: FakeRadio) -> None:
    entry = await setup_toy(hass, radio, NORA, model_key="A", adv_name="LVS-Nora")
    client = radio.client(LOVENSE_ADDRESS)
    pattern = Pattern(
        name="Spin",
        tracks={"vibrate": [Keyframe(0, 0.5)], "rotate": [Keyframe(0, -1.0), Keyframe(5000, -1.0)]},
    )
    entry.runtime_data.player.async_play(pattern)
    await wait_for(lambda: b"Rotate:20;" in client.writes and b"Vibrate:10;" in client.writes)
    assert b"RotateChange;" in client.writes  # negative = the other direction


async def test_adapt_patterns_switch(hass: HomeAssistant, radio: FakeRadio) -> None:
    entry = await setup_toy(hass, radio, NORA, model_key="A", adv_name="LVS-Nora")
    client = radio.client(LOVENSE_ADDRESS)
    switch = next(
        state.entity_id
        for state in hass.states.async_all("switch")
        if state.entity_id.endswith("adapt_patterns")
    )
    assert hass.states.get(switch).state == "on"
    # a vibration-only pattern turns the head too...
    entry.runtime_data.player.async_play(
        Pattern(name="Buzz", tracks={"vibrate": [Keyframe(0, 0.5)]})
    )
    await wait_for(lambda: b"Rotate:10;" in client.writes)
    # ...until adaptation is off: the head stops, vibration goes on
    await hass.services.async_call("switch", "turn_off", {"entity_id": switch}, blocking=True)
    await wait_for(lambda: client.writes[-1] == b"Rotate:0;")
    client.writes.clear()
    await asyncio.sleep(0.35)  # a few ticks
    assert not any(write.startswith(b"Rotate:") for write in client.writes)
    assert entry.runtime_data.player.playing


async def test_play_once_stops_at_the_end(hass: HomeAssistant, radio: FakeRadio) -> None:
    entry = await setup_toy(hass, radio)
    player = entry.runtime_data.player
    client = radio.client(LOVENSE_ADDRESS)
    player.async_play_sequence([10, 10], loop=False)  # 2 steps of 0.5 s
    await wait_for(lambda: b"Vibrate:10;" in client.writes)
    await wait_for(lambda: not player.playing, timeout=3)
    assert client.writes[-1] == b"Vibrate:0;"


async def test_library_pattern_skips_a_silent_intro(hass: HomeAssistant, radio: FakeRadio) -> None:
    """Pressing play is felt at once: a near-silent beginning is skipped."""
    entry = await setup_toy(hass, radio)
    player = entry.runtime_data.player
    quiet = from_levels([0] * 6 + [10, 10], 1000, name="Quiet start")  # 6 s of nothing
    item = player.library.async_save(quiet)
    player.async_play(item)
    assert 5_000 <= player.position_ms <= 6_000
    # an ad-hoc pattern (the editor's try-out) starts where it is asked to
    player.async_play(quiet)
    assert player.position_ms == 0
    await player.async_stop()


async def test_pack_session_starts_at_once(hass: HomeAssistant, radio: FakeRadio) -> None:
    """A pack session plays its head right away, then the whole of it, same position."""
    entry = await setup_toy(hass, radio)
    player = entry.runtime_data.player
    item = player.library.get("pack:005")
    assert not item.ready
    player.async_play(item)
    await wait_for(lambda: player.playing, timeout=3)
    await wait_for(lambda: item.ready and player.pattern is item.pattern, timeout=5)
    assert player.item is item
    await player.async_stop()


async def test_repeat_all_walks_the_category(hass: HomeAssistant, radio: FakeRadio) -> None:
    entry = await setup_toy(hass, radio)
    player = entry.runtime_data.player
    library = player.library
    first = library.async_save(from_levels([5], 100, name="A"))
    library.async_save(from_levels([9], 100, name="B"))
    player.async_set_repeat("all")
    player.async_play(first)
    await wait_for(lambda: player.item is not None and player.item.name == "B", timeout=3)
    await hass.services.async_call(
        "media_player", "media_next_track", {"entity_id": PLAYER}, blocking=True
    )
    assert player.item.name == "A"


async def test_media_browser_folders(hass: HomeAssistant, radio: FakeRadio) -> None:
    await setup_toy(hass, radio)
    entity = hass.data["entity_components"]["media_player"].get_entity(PLAYER)
    root = await entity.async_browse_media()
    assert [child.media_content_id for child in root.children] == [
        "category:generated",
        "category:pack",
    ]  # "My patterns" appears once there is one
    folder = await entity.async_browse_media(media_content_id="category:pack")
    assert len(folder.children) == 100
    await hass.services.async_call(
        "media_player",
        "play_media",
        {"entity_id": PLAYER, "media_content_type": "music", "media_content_id": "pack:001"},
        blocking=True,
    )
    await hass.async_block_till_done()  # a pack session is built in a worker thread first
    assert hass.states.get(PLAYER).attributes["media_title"] == "Wave 01"
    await hass.services.async_call(
        "media_player", "shuffle_set", {"entity_id": PLAYER, "shuffle": True}, blocking=True
    )
    assert hass.states.get(PLAYER).attributes["shuffle"] is True


async def test_save_typed_sequence(hass: HomeAssistant, radio: FakeRadio) -> None:
    await setup_toy(hass, radio)
    await hass.services.async_call(
        "text", "set_value", {"entity_id": SEQUENCE, "value": "5,10,0"}, blocking=True
    )
    await hass.services.async_call(
        "button", "press", {"entity_id": "button.lovense_lush_save_pattern"}, blocking=True
    )
    item = get_library(hass).find("My pattern")
    assert item is not None
    assert item.editable
    assert hass.states.get(SELECT).state == "My pattern"


# -- actions ---------------------------------------------------------------------------


async def test_play_pattern_action(hass: HomeAssistant, radio: FakeRadio) -> None:
    entry = await setup_toy(hass, radio)
    client = radio.client(LOVENSE_ADDRESS)
    await hass.services.async_call(
        DOMAIN,
        "play_pattern",
        {"device_id": _device_id(hass), "pattern": "Pulse", "intensity": 50, "minutes": 1},
        blocking=True,
    )
    await wait_for(lambda: b"Vibrate:10;" in client.writes)
    assert entry.runtime_data.player.intensity == 50
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=1, seconds=1))
    await hass.async_block_till_done()
    await wait_for(lambda: not entry.runtime_data.player.playing)
    await wait_for(lambda: client.writes[-1] == b"Vibrate:0;")

    # inline patterns work too, and unknown references are rejected
    await hass.services.async_call(
        DOMAIN, "play_pattern", {"device_id": _device_id(hass), "pattern": "3,6"}, blocking=True
    )
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            DOMAIN,
            "play_pattern",
            {"device_id": _device_id(hass), "pattern": "Nope"},
            blocking=True,
        )
    assert err.value.translation_key == "unknown_pattern"


async def test_import_export_delete_actions(hass: HomeAssistant, radio: FakeRadio) -> None:
    await setup_toy(hass, radio)
    result = await hass.services.async_call(
        DOMAIN,
        "import_pattern",
        {"content": "V:1;F:v;S:100#20;0;20", "name": "Blink"},
        blocking=True,
        return_response=True,
    )
    assert result["name"] == "Blink"
    exported = await hass.services.async_call(
        DOMAIN, "export_pattern", {"pattern": "Blink"}, blocking=True, return_response=True
    )
    assert exported["content"].startswith("LWP1:")
    funscript = await hass.services.async_call(
        DOMAIN,
        "export_pattern",
        {"pattern": "Blink", "format": "funscript"},
        blocking=True,
        return_response=True,
    )
    assert json.loads(funscript["content"])["actions"]
    await hass.services.async_call(DOMAIN, "delete_pattern", {"pattern": "Blink"}, blocking=True)
    assert get_library(hass).find("Blink") is None
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "delete_pattern", {"pattern": "Wave"}, blocking=True)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "import_pattern", {"content": "not a pattern"}, blocking=True
        )


async def test_import_from_url(hass: HomeAssistant, radio: FakeRadio, aioclient_mock) -> None:
    await setup_toy(hass, radio)
    script = {"actions": [{"at": 0, "pos": 0}, {"at": 300, "pos": 100}]}
    aioclient_mock.get("https://example.com/clip.twist.funscript", text=json.dumps(script))
    result = await hass.services.async_call(
        DOMAIN,
        "import_pattern",
        {"url": "https://example.com/clip.twist.funscript"},
        blocking=True,
        return_response=True,
    )
    assert result["name"] == "clip"
    assert result["tracks"] == ["rotate"]


# -- websocket -------------------------------------------------------------------------


async def test_websocket_api(hass: HomeAssistant, radio: FakeRadio, hass_ws_client) -> None:
    entry = await setup_toy(hass, radio)
    client = await hass_ws_client(hass)

    await client.send_json_auto_id(
        {"type": f"{DOMAIN}/patterns/import", "content": "5,10,20", "name": "WS"}
    )
    response = await client.receive_json()
    assert response["success"]
    pattern = response["result"]["pattern"]

    await client.send_json_auto_id({"type": f"{DOMAIN}/patterns/save", "pattern": pattern})
    response = await client.receive_json()
    saved_id = response["result"]["id"]

    await client.send_json_auto_id({"type": f"{DOMAIN}/patterns/list"})
    response = await client.receive_json()
    assert any(item["id"] == saved_id for item in response["result"]["patterns"])

    await client.send_json_auto_id({"type": f"{DOMAIN}/patterns/get", "pattern_id": saved_id})
    response = await client.receive_json()
    assert response["result"]["pattern"]["name"] == "WS"

    await client.send_json_auto_id(
        {"type": f"{DOMAIN}/patterns/preview", "device_id": _device_id(hass), "pattern": pattern}
    )
    response = await client.receive_json()
    assert response["success"]
    assert entry.runtime_data.player.playing

    await client.send_json_auto_id({"type": f"{DOMAIN}/patterns/delete", "pattern_id": saved_id})
    assert (await client.receive_json())["success"]
    await client.send_json_auto_id(
        {"type": f"{DOMAIN}/patterns/save", "pattern": {"tracks": {"bad": []}}}
    )
    assert (await client.receive_json())["error"]["code"] == "invalid_pattern"


# -- import through the options flow ------------------------------------------------------


async def test_options_flow_import(hass: HomeAssistant, radio: FakeRadio) -> None:
    entry = await setup_toy(hass, radio)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "import_pattern"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"funscript_mode": "speed"}
    )
    assert result["errors"] == {"base": "no_source"}

    with patch("custom_components.lovense_wevibe.config_flow.process_uploaded_file") as uploaded:
        path = uploaded.return_value.__enter__.return_value
        path.stat.return_value.st_size = 40
        path.read_text.return_value = "V:1;F:v;S:100#10;20"
        path.name = "flash.txt"
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {"file": "0123456789abcdef0123456789abcdef", "funscript_mode": "speed"},
        )
    assert result["step_id"] == "import_confirm"
    assert result["description_placeholders"]["name"] == "flash"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "pattern_imported"
    assert get_library(hass).find("flash") is not None
    assert not entry.runtime_data.player.playing  # importing never plays


# -- Pattern Studio ------------------------------------------------------------------


async def test_panel_registered_and_served(
    hass: HomeAssistant, radio: FakeRadio, hass_client
) -> None:
    await setup_toy(hass, radio)
    panels = hass.data["frontend_panels"]
    panel = panels["pattern-studio"]
    assert panel.require_admin is False
    module_url = panel.config["_panel_custom"]["module_url"]
    assert module_url.startswith(f"/{DOMAIN}_static/pattern-studio.js?v=")
    client = await hass_client()
    response = await client.get(module_url)
    assert response.status == 200
    assert "lovense-pattern-studio" in await response.text()

    # the dashboard card loads on every dashboard
    from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL

    (card,) = [url for url in hass.data[DATA_EXTRA_MODULE_URL].urls if "toy-card" in url]
    assert card.startswith(f"/{DOMAIN}_static/lovense-toy-card.js?v=")
    response = await client.get(card)
    assert response.status == 200
    assert "lovense-toy-card" in await response.text()


async def test_studio_api_for_regular_users(
    hass: HomeAssistant, radio: FakeRadio, hass_ws_client
) -> None:
    """A regular (non-admin) user drives toys and keeps the library."""
    from homeassistant.auth.const import GROUP_ID_USER

    entry = await setup_toy(hass, radio)
    user = await hass.auth.async_create_user("Guest", group_ids=[GROUP_ID_USER])
    refresh = await hass.auth.async_create_refresh_token(user, "https://example.com/app")
    client = await hass_ws_client(hass, hass.auth.async_create_access_token(refresh))

    await client.send_json_auto_id({"type": f"{DOMAIN}/toys"})
    toys = (await client.receive_json())["result"]["toys"]
    assert toys == [
        {
            "device_id": _device_id(hass),
            "name": "Lovense Lush",
            "connected": True,
            "tracks": ["vibrate"],
            "levels": {"vibrate": 20},
            "start_level": 0.0,
            "programs": False,
            "power_scale": 1.0,
            "intensity": 100.0,
        }
    ]

    pattern = from_levels([10, 20], 500, name="Studio").to_dict()
    await client.send_json_auto_id({"type": f"{DOMAIN}/patterns/save", "pattern": pattern})
    assert (await client.receive_json())["success"]  # not admin-only

    await client.send_json_auto_id(
        {
            "type": f"{DOMAIN}/patterns/preview",
            "device_id": _device_id(hass),
            "pattern": pattern,
            "position_ms": 600,
        }
    )
    result = (await client.receive_json())["result"]
    assert result["position_ms"] == 600
    assert result["duration_ms"] == 1000
    player = entry.runtime_data.player
    assert player.playing

    await client.send_json_auto_id(
        {"type": f"{DOMAIN}/patterns/preview_stop", "device_id": _device_id(hass)}
    )
    assert (await client.receive_json())["success"]
    assert not player.playing


async def test_read_only_users_only_look_and_stop(
    hass: HomeAssistant, radio: FakeRadio, hass_ws_client, hass_read_only_access_token
) -> None:
    """A read-only user sees the studio but drives nothing and changes nothing."""
    entry = await setup_toy(hass, radio)
    client = await hass_ws_client(hass, hass_read_only_access_token)
    device_id = _device_id(hass)

    async def ask(**message):
        await client.send_json_auto_id(message)
        return await client.receive_json()

    assert (await ask(type=f"{DOMAIN}/toys"))["success"]
    assert (await ask(type=f"{DOMAIN}/patterns/list"))["success"]
    pattern = from_levels([10, 20], 500, name="Nope").to_dict()
    denied = [
        await ask(type=f"{DOMAIN}/patterns/save", pattern=pattern),
        await ask(
            type=f"{DOMAIN}/patterns/preview", device_id=device_id, pattern=pattern, position_ms=0
        ),
        await ask(type=f"{DOMAIN}/patterns/live", device_id=device_id, values={"vibrate": 1}),
        await ask(type=f"{DOMAIN}/together/level", device_ids=[device_id], share=1),
    ]
    assert [reply["error"]["code"] for reply in denied] == ["unauthorized"] * 4
    assert not entry.runtime_data.player.playing
    # stopping is never refused
    assert (await ask(type=f"{DOMAIN}/together/stop", device_ids=[device_id]))["success"]
    assert (await ask(type=f"{DOMAIN}/patterns/preview_stop", device_id=device_id))["success"]

    # the integration's own actions check the same way
    await client.send_json_auto_id(
        {
            "type": "call_service",
            "domain": DOMAIN,
            "service": "vibrate_for",
            "service_data": {"device_id": device_id, "level": 10, "minutes": 1},
        }
    )
    assert not (await client.receive_json())["success"]
    await client.send_json_auto_id(
        {"type": "call_service", "domain": DOMAIN, "service": "stop_all", "service_data": {}}
    )
    assert (await client.receive_json())["success"]


async def test_live_control_and_watchdog(
    hass: HomeAssistant, radio: FakeRadio, hass_ws_client
) -> None:
    entry = await setup_toy(hass, radio, options={"max_level": 10})
    client = radio.client(LOVENSE_ADDRESS)
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id(
        {
            "type": f"{DOMAIN}/patterns/live",
            "device_id": _device_id(hass),
            "values": {"vibrate": 0.5},
        }
    )
    assert (await ws.receive_json())["success"]
    await wait_for(lambda: client.writes[-1] == b"Vibrate:5;")  # half of the toy's cap
    # the client goes quiet: the watchdog switches the toy off
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=3))
    await wait_for(lambda: client.writes[-1] == b"Vibrate:0;")
    assert not entry.runtime_data.player.playing


async def test_channel_plan(hass: HomeAssistant, radio: FakeRadio, hass_ws_client) -> None:
    await setup_toy(hass, radio)
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id(
        {"type": f"{DOMAIN}/patterns/plan", "device_id": _device_id(hass), "tracks": ["rotate"]}
    )
    result = (await ws.receive_json())["result"]
    assert result["channels"][0]["track"] == "rotate"
    assert result["channels"][0]["mode"] in ("direct", "adapted")
    await ws.send_json_auto_id(
        {"type": f"{DOMAIN}/patterns/plan", "device_id": _device_id(hass), "tracks": ["nope"]}
    )
    assert not (await ws.receive_json())["success"]


async def test_convert_and_fetch(
    hass: HomeAssistant,
    radio: FakeRadio,
    hass_ws_client,
    hass_read_only_access_token,
    aioclient_mock,
) -> None:
    await setup_toy(hass, radio)
    pattern = from_levels([10, 20], 500, name="Draft").to_dict()
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id(
        {"type": f"{DOMAIN}/patterns/convert", "pattern": pattern, "format": "share_code"}
    )
    code = (await ws.receive_json())["result"]["content"]
    assert pattern_codec.decode_share_code(code).name == "Draft"

    aioclient_mock.get("https://example.com/p.txt", text="V:1;F:v;S:100#20;0")
    await ws.send_json_auto_id(
        {"type": f"{DOMAIN}/patterns/fetch", "url": "https://example.com/p.txt"}
    )
    result = (await ws.receive_json())["result"]
    assert result["pattern"]["name"] == "p"
    assert result["duration_ms"] == 200

    user_ws = await hass_ws_client(hass, hass_read_only_access_token)
    await user_ws.send_json_auto_id(
        {"type": f"{DOMAIN}/patterns/fetch", "url": "https://example.com/p.txt"}
    )
    assert (await user_ws.receive_json())["error"]["code"] == "unauthorized"


async def test_toy_entities_by_role(hass: HomeAssistant, radio: FakeRadio, hass_ws_client) -> None:
    await setup_toy(hass, radio, NORA, model_key="A", adv_name="LVS-Nora")
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id({"type": f"{DOMAIN}/toy", "device_id": _device_id(hass)})
    result = (await ws.receive_json())["result"]
    entities = result["entities"]
    assert entities["pattern_player"] == "media_player.lovense_nora_patterns"
    assert entities["battery"] == "sensor.lovense_nora_battery"
    assert entities["connected"] == "binary_sensor.lovense_nora_connected"
    vibrate, rotate = result["outputs"]
    assert vibrate == {
        "kind": "vibrate",
        "index": 0,
        "range": [0, 20],
        "level": "number.lovense_nora_vibration",
        "enabled": "switch.lovense_nora_vibration_in_patterns",
        "power": "number.lovense_nora_vibration_power",
    }
    assert rotate["range"] == [-20, 20]
    # the power of one output type scales what patterns give it
    await hass.services.async_call(
        "number", "set_value", {"entity_id": rotate["power"], "value": 50}, blocking=True
    )
    player = hass.config_entries.async_loaded_entries(DOMAIN)[0].runtime_data.player
    assert player.output_gain["rotate"] == 0.5


async def test_sleep_timer(hass: HomeAssistant, radio: FakeRadio) -> None:
    entry = await setup_toy(hass, radio)
    player = entry.runtime_data.player
    client = radio.client(LOVENSE_ADDRESS)
    player.async_play_sequence([10])
    await wait_for(lambda: b"Vibrate:10;" in client.writes)
    await hass.services.async_call(
        DOMAIN, "sleep_timer", {"device_id": _device_id(hass), "minutes": 30}, blocking=True
    )
    assert player.timer_ends is not None
    await hass.async_block_till_done()
    state = next(
        s for s in hass.states.async_all("media_player") if s.attributes.get("sleep_timer_ends")
    )
    assert dt_util.parse_datetime(state.attributes["sleep_timer_ends"]) == player.timer_ends

    # 0 cancels
    await hass.services.async_call(
        DOMAIN, "sleep_timer", {"device_id": _device_id(hass), "minutes": 0}, blocking=True
    )
    assert player.timer_ends is None

    # it fades the pattern out, then stops everything
    player.async_set_sleep_timer(1)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=1, seconds=1))
    await hass.async_block_till_done()
    await wait_for(lambda: 0 < player.fade < 1)
    await wait_for(lambda: not player.playing)
    await wait_for(lambda: client.writes[-1] == b"Vibrate:0;")
    assert player.fade == 1.0
    assert player.timer_ends is None


async def test_sleep_timer_survives_manual_control(hass: HomeAssistant, radio: FakeRadio) -> None:
    entry = await setup_toy(hass, radio)
    player = entry.runtime_data.player
    client = radio.client(LOVENSE_ADDRESS)
    player.async_play_sequence([10])
    player.async_set_sleep_timer(5)
    # a slider stops the pattern, not the timer
    player.async_stop_patterns()
    assert player.timer_ends is not None
    entry.runtime_data.toy.async_set_level("vibrate", 0, 7)
    await wait_for(lambda: b"Vibrate:7;" in client.writes)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=5, seconds=1))
    await hass.async_block_till_done()
    # queries (battery, settings) may come in between: the last level counts
    await wait_for(
        lambda: [w for w in client.writes if w.startswith(b"Vibrate")][-1] == b"Vibrate:0;"
    )


async def test_studio_pin_lock(
    hass: HomeAssistant, radio: FakeRadio, hass_ws_client, hass_read_only_access_token
) -> None:
    await setup_toy(hass, radio)
    admin = await hass_ws_client(hass)
    user = await hass_ws_client(hass, hass_read_only_access_token)

    async def ask(client, **message):
        await client.send_json_auto_id(message)
        return await client.receive_json()

    status = await ask(user, type=f"{DOMAIN}/studio/lock")
    assert status["result"] == {"enabled": False, "lock_minutes": 5, "length": 0}
    # no PIN: anything unlocks
    assert (await ask(user, type=f"{DOMAIN}/studio/unlock", pin=""))["result"]["ok"]

    # only an admin sets it, and only 4-8 digits
    assert not (await ask(user, type=f"{DOMAIN}/studio/set_pin", pin="1234"))["success"]
    assert not (await ask(admin, type=f"{DOMAIN}/studio/set_pin", pin="12a4"))["success"]
    result = await ask(admin, type=f"{DOMAIN}/studio/set_pin", pin="2468", lock_minutes=10)
    assert result["result"] == {"enabled": True, "lock_minutes": 10, "length": 4}

    assert (await ask(user, type=f"{DOMAIN}/studio/unlock", pin="2468"))["result"]["ok"]
    for _ in range(4):
        answer = (await ask(user, type=f"{DOMAIN}/studio/unlock", pin="0000"))["result"]
        assert answer == {"ok": False, "wait": 0}
    # the fifth miss starts the waiting, and while waiting even the right PIN is refused
    assert (await ask(user, type=f"{DOMAIN}/studio/unlock", pin="0000"))["result"]["wait"] == 30
    answer = (await ask(user, type=f"{DOMAIN}/studio/unlock", pin="2468"))["result"]
    assert not answer["ok"]
    assert answer["wait"] > 0

    # minutes alone keep the PIN
    result = await ask(admin, type=f"{DOMAIN}/studio/set_pin", lock_minutes=3)
    assert result["result"] == {"enabled": True, "lock_minutes": 3, "length": 4}

    # removing the PIN opens it again
    await ask(admin, type=f"{DOMAIN}/studio/set_pin", pin=None)
    assert (await ask(user, type=f"{DOMAIN}/studio/unlock", pin="9999"))["result"]["ok"]


async def test_play_pattern_fade_in(hass: HomeAssistant, radio: FakeRadio) -> None:
    entry = await setup_toy(hass, radio)
    player = entry.runtime_data.player
    await hass.services.async_call(
        DOMAIN,
        "play_pattern",
        {"device_id": _device_id(hass), "pattern": "10", "intensity": 80, "fade_in": 0.02},
        blocking=True,
    )
    # starts as a whisper, ends at the intensity asked for
    assert player.intensity == 5
    await wait_for(lambda: player.intensity == 80)
    # a hand on the slider stops the ramp
    await hass.services.async_call(
        DOMAIN,
        "play_pattern",
        {"device_id": _device_id(hass), "pattern": "10", "intensity": 80, "fade_in": 1},
        blocking=True,
    )
    player.async_set_intensity(40)
    await asyncio.sleep(1.2)
    assert player.intensity == 40


async def test_favorites_playlists_and_queue(
    hass: HomeAssistant, radio: FakeRadio, hass_ws_client, hass_read_only_access_token
) -> None:
    entry = await setup_toy(hass, radio)
    player = entry.runtime_data.player
    mine = await hass_ws_client(hass)
    other = await hass_ws_client(hass, hass_read_only_access_token)

    async def ask(client, **message):
        await client.send_json_auto_id(message)
        return await client.receive_json()

    assert (await ask(mine, type=f"{DOMAIN}/user/get"))["result"] == {
        "favorites": [],
        "playlists": [],
    }
    result = await ask(mine, type=f"{DOMAIN}/user/favorite", pattern_id="pack:003", favorite=True)
    await ask(mine, type=f"{DOMAIN}/user/favorite", pattern_id="pack:010", favorite=True)
    result = await ask(mine, type=f"{DOMAIN}/user/get")
    assert result["result"]["favorites"] == ["pack:010", "pack:003"]
    # every user has their own
    assert (await ask(other, type=f"{DOMAIN}/user/get"))["result"]["favorites"] == []
    assert not (await ask(mine, type=f"{DOMAIN}/user/favorite", pattern_id="nope", favorite=True))[
        "success"
    ]

    saved = await ask(
        mine,
        type=f"{DOMAIN}/user/playlist_save",
        name="Evening",
        items=["generated:wave", "generated:pulse", "generated:wave", "gone"],
    )
    playlist_id = saved["result"]["playlist_id"]
    (playlist,) = saved["result"]["playlists"]
    assert playlist == {
        "id": playlist_id,
        "name": "Evening",
        "items": ["generated:wave", "generated:pulse"],
    }

    # a playlist plays in turn, next follows it, the player names it
    await ask(
        mine,
        type=f"{DOMAIN}/patterns/play_queue",
        device_id=_device_id(hass),
        ids=playlist["items"],
        name="Evening",
    )
    assert player.item.id == "generated:wave"
    player.async_skip(1)
    assert player.item.id == "generated:pulse"
    player.async_skip(1)
    assert player.item.id == "generated:wave"
    await hass.async_block_till_done()
    state = next(iter(hass.states.async_all("media_player")))
    assert state.attributes["queue_name"] == "Evening"

    # something from outside the playlist ends it; clearing forgets everything
    player.async_play(player.library.get("generated:ramp"))
    assert player.queue is None
    await hass.services.async_call(
        "media_player", "clear_playlist", {"entity_id": state.entity_id}, blocking=True
    )
    assert player.item is None
    assert not player.playing

    renamed = await ask(
        mine,
        type=f"{DOMAIN}/user/playlist_save",
        playlist_id=playlist_id,
        name="Night",
        items=["generated:pulse"],
    )
    assert renamed["result"]["playlists"][0]["name"] == "Night"
    deleted = await ask(mine, type=f"{DOMAIN}/user/playlist_delete", playlist_id=playlist_id)
    assert deleted["result"]["playlists"] == []


async def test_rename_pattern(hass: HomeAssistant, radio: FakeRadio, hass_ws_client) -> None:
    await setup_toy(hass, radio)
    client = await hass_ws_client(hass)

    async def ask(**message):
        await client.send_json_auto_id(message)
        return await client.receive_json()

    for name in ("Morning", "Evening"):
        pattern = from_levels([10, 20], 500, name=name).to_dict()
        saved = await ask(type=f"{DOMAIN}/patterns/save", pattern=pattern)
    evening = saved["result"]["id"]
    renamed = await ask(type=f"{DOMAIN}/patterns/rename", pattern_id=evening, name=" Night ")
    assert renamed["result"]["name"] == "Night"
    # names stay unique, built-ins cannot be renamed
    clash = await ask(type=f"{DOMAIN}/patterns/rename", pattern_id=evening, name="Morning")
    assert clash["result"]["name"] == "Morning (2)"
    built_in = await ask(type=f"{DOMAIN}/patterns/rename", pattern_id="pack:001", name="Mine")
    assert not built_in["success"]
    got = await ask(type=f"{DOMAIN}/patterns/get", pattern_id=evening)
    assert got["result"]["pattern"]["name"] == "Morning (2)"


# -- programs on the toy ------------------------------------------------------------------


async def test_programs_on_the_toy(
    hass: HomeAssistant, radio: FakeRadio, hass_ws_client, monkeypatch: pytest.MonkeyPatch
) -> None:
    """List, upload a library pattern, delete: as Lovense Remote does it."""
    monkeypatch.setattr("custom_components.lovense_wevibe.toy.PROGRAM_CHUNK_INTERVAL", 0)
    entry = await setup_toy(hass, radio, GEMINI, model_key="N", adv_name="LVS-Gemini")
    toy = entry.runtime_data.toy
    await wait_for(lambda: toy.programs == [0, 1, 2])
    # learnt once, remembered by the entry for the next start
    assert entry.data["programs"] is True
    client = await hass_ws_client(hass)
    device_id = _device_id(hass)

    await client.send_json_auto_id({"type": f"{DOMAIN}/toys"})
    assert (await client.receive_json())["result"]["toys"][0]["programs"] is True

    await client.send_json_auto_id({"type": f"{DOMAIN}/programs/list", "device_id": device_id})
    result = (await client.receive_json())["result"]
    assert result["programs"][1] == {"index": 1, "digits": "346797643"}  # two replies
    assert result["slots"] == 10

    pattern = from_levels([6, 17, 18, 18, 18, 18, 18, 18, 15, 1], 100).to_dict()
    await client.send_json_auto_id(
        {"type": f"{DOMAIN}/programs/upload", "device_id": device_id, "pattern": pattern}
    )
    response = await client.receive_json()
    assert response["result"]["digits"] == "2788888861"  # what the app stores
    events = []
    while not events or "slot" not in events[-1]:
        events.append((await client.receive_json())["event"])
    assert events[-1] == {"slot": 3}
    assert events[0] == {"done": 1, "total": 2}
    sent = radio.client(LOVENSE_ADDRESS).writes
    assert b"Pl3:1/2:27888;" in sent
    assert b"Pl3:2/2:88861;" in sent
    assert radio.profiles[LOVENSE_ADDRESS].programs[3] == "2788888861"
    assert toy.programs == [0, 1, 2, 3]

    await client.send_json_auto_id(
        {"type": f"{DOMAIN}/programs/delete", "device_id": device_id, "index": 0}
    )
    assert (await client.receive_json())["result"]["programs"] == [1, 2, 3]


async def test_programs_full_and_unsupported(
    hass: HomeAssistant, radio: FakeRadio, hass_ws_client, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("custom_components.lovense_wevibe.toy.PROGRAM_CHUNK_INTERVAL", 0)
    full = replace(GEMINI, programs={i: "9" for i in range(10)})
    entry = await setup_toy(hass, radio, full, model_key="N", adv_name="LVS-Gemini")
    await wait_for(lambda: entry.runtime_data.toy.programs is not None)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id(
        {
            "type": f"{DOMAIN}/programs/upload",
            "device_id": _device_id(hass),
            "pattern": from_levels([20], 100).to_dict(),
        }
    )
    assert (await client.receive_json())["success"]
    assert (await client.receive_json())["event"] == {"error": "programs_full"}


async def test_toy_without_programs(hass: HomeAssistant, radio: FakeRadio) -> None:
    entry = await setup_toy(hass, radio)
    toy = entry.runtime_data.toy
    await wait_for(lambda: b"GetPatten;" in radio.client(LOVENSE_ADDRESS).writes)
    await hass.async_block_till_done()
    assert toy.programs is None
    assert not toy.programs_supported
    assert not entry.data.get("programs")
