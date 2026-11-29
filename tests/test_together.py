"""Follow an entity, and toys playing together as a group."""

from __future__ import annotations

from homeassistant.const import STATE_IDLE, STATE_PAUSED, STATE_PLAYING
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
import pytest

from custom_components.lovense_wevibe.const import DOMAIN

from .conftest import LOVENSE_ADDRESS, NORA, FakeRadio, setup_toy, wait_for

LUSH_PLAYER = "media_player.lovense_lush_patterns"
NORA_PLAYER = "media_player.lovense_nora_patterns"
NORA_ADDRESS = "AA:BB:CC:DD:EE:03"


def _device_id(hass: HomeAssistant, address: str) -> str:
    (device,) = dr.async_get(hass).async_get_devices(
        connections={(dr.CONNECTION_BLUETOOTH, address)}
    )
    return device.id


async def test_follow_an_input_number(hass: HomeAssistant, radio: FakeRadio) -> None:
    assert await async_setup_component(
        hass,
        "input_number",
        {
            "input_number": {
                "pulse": {"name": "Pulse", "min": 0, "max": 50, "step": 1, "initial": 0}
            }
        },
    )
    entry = await setup_toy(hass, radio)
    client = radio.client(LOVENSE_ADDRESS)
    player = entry.runtime_data.player

    await hass.services.async_call(
        DOMAIN,
        "follow",
        {"device_id": _device_id(hass, LOVENSE_ADDRESS), "entity_id": "input_number.pulse"},
        blocking=True,
    )
    state = hass.states.get(LUSH_PLAYER)
    assert state.state == STATE_PLAYING
    assert state.attributes["media_title"] == "Pulse"
    assert state.attributes["media_content_id"] == "input_number.pulse"

    # the range comes from the helper itself: 25 of 0..50 = half power
    await hass.services.async_call(
        "input_number", "set_value", {"entity_id": "input_number.pulse", "value": 25}, blocking=True
    )
    await wait_for(lambda: client.writes[-1] == b"Vibrate:10;")
    # paused: off; resumed: back to the current value
    player.async_set_paused(True)
    await wait_for(lambda: client.writes[-1] == b"Vibrate:0;")
    player.async_set_paused(False)
    await wait_for(lambda: client.writes[-1] == b"Vibrate:10;")
    # anything that is not a number counts as zero
    hass.states.async_set("input_number.pulse", "unavailable")
    await wait_for(lambda: client.writes[-1] == b"Vibrate:0;")

    # a pattern takes over and the subscription ends
    player.async_play_sequence([5])
    assert player.follow is None


async def test_follow_rejects_bad_input(hass: HomeAssistant, radio: FakeRadio) -> None:
    await setup_toy(hass, radio)
    hass.states.async_set("sensor.flat", "3", {"min": 1, "max": 1})
    for entity_id in ("sensor.missing", "sensor.flat"):
        with pytest.raises(ServiceValidationError):
            await hass.services.async_call(
                DOMAIN,
                "follow",
                {"device_id": _device_id(hass, LOVENSE_ADDRESS), "entity_id": entity_id},
                blocking=True,
            )


async def test_follow_an_attribute(hass: HomeAssistant, radio: FakeRadio) -> None:
    entry = await setup_toy(hass, radio)
    client = radio.client(LOVENSE_ADDRESS)
    hass.states.async_set("light.lamp", "on", {"brightness": 0})
    entry.runtime_data.player.async_follow("light.lamp", attribute="brightness", low=0, high=255)
    hass.states.async_set("light.lamp", "on", {"brightness": 255})
    await wait_for(lambda: client.writes[-1] == b"Vibrate:20;")


async def test_toys_play_together(hass: HomeAssistant, radio: FakeRadio) -> None:
    lush = await setup_toy(hass, radio)
    nora = await setup_toy(
        hass, radio, NORA, address=NORA_ADDRESS, model_key="A", adv_name="LVS-Nora"
    )
    lush_client, nora_client = radio.client(LOVENSE_ADDRESS), radio.client(NORA_ADDRESS)

    await hass.services.async_call(
        "media_player",
        "join",
        {"entity_id": LUSH_PLAYER, "group_members": [NORA_PLAYER]},
        blocking=True,
    )
    assert hass.states.get(LUSH_PLAYER).attributes["group_members"] == [LUSH_PLAYER, NORA_PLAYER]
    assert hass.states.get(NORA_PLAYER).attributes["group_members"] == [LUSH_PLAYER, NORA_PLAYER]

    # the leader plays; the Nora follows with its own outputs (rotation derived)
    lush.runtime_data.player.async_play_sequence([10])
    await wait_for(lambda: lush_client.writes[-1] == b"Vibrate:10;")
    await wait_for(
        lambda: b"Vibrate:10;" in nora_client.writes and b"Rotate:10;" in nora_client.writes
    )
    await hass.async_block_till_done()
    assert hass.states.get(NORA_PLAYER).state == STATE_PLAYING
    assert not nora.runtime_data.player.playing  # driven, not playing on its own

    # a command on the member controls the group
    await hass.services.async_call(
        "media_player", "media_pause", {"entity_id": NORA_PLAYER}, blocking=True
    )
    assert hass.states.get(LUSH_PLAYER).state == STATE_PAUSED
    await wait_for(
        lambda: (
            nora_client.writes[-2:]
            in ([b"Vibrate:0;", b"Rotate:0;"], [b"Rotate:0;", b"Vibrate:0;"])
        )
    )
    await hass.services.async_call(
        "media_player", "media_play", {"entity_id": NORA_PLAYER}, blocking=True
    )
    await wait_for(lambda: b"Vibrate:10;" in nora_client.writes[-3:])

    # leaving the group switches the member off; the leader goes on
    await hass.services.async_call(
        "media_player", "unjoin", {"entity_id": NORA_PLAYER}, blocking=True
    )
    await wait_for(lambda: b"Vibrate:0;" in nora_client.writes[-2:])
    await hass.async_block_till_done()
    assert hass.states.get(NORA_PLAYER).state == STATE_IDLE
    assert hass.states.get(LUSH_PLAYER).state == STATE_PLAYING
    assert hass.states.get(LUSH_PLAYER).attributes["group_members"] == []


async def test_join_only_toys(hass: HomeAssistant, radio: FakeRadio) -> None:
    await setup_toy(hass, radio)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            "media_player",
            "join",
            {"entity_id": LUSH_PLAYER, "group_members": ["media_player.kitchen"]},
            blocking=True,
        )


async def test_together_mode(hass: HomeAssistant, radio: FakeRadio, hass_ws_client) -> None:
    """Pattern Studio's Together tab: one level and one pattern, each toy its own way."""
    from custom_components.lovense_wevibe.pattern_model import from_levels

    lush = await setup_toy(hass, radio)
    await setup_toy(hass, radio, NORA, address=NORA_ADDRESS, model_key="A", adv_name="LVS-Nora")
    lush_client, nora_client = radio.client(LOVENSE_ADDRESS), radio.client(NORA_ADDRESS)
    ids = [_device_id(hass, LOVENSE_ADDRESS), _device_id(hass, NORA_ADDRESS)]
    ws = await hass_ws_client(hass)

    async def ask(**message):
        await ws.send_json_auto_id(message)
        return await ws.receive_json()

    # the Nora's person is more sensitive: half the power
    await hass.services.async_call(
        "media_player", "volume_set", {"entity_id": NORA_PLAYER, "volume_level": 0.5}, blocking=True
    )
    result = await ask(type=f"{DOMAIN}/together/level", device_ids=ids, share=0.5)
    assert result["result"] == {"toys": 2}
    await wait_for(lambda: lush_client.writes[-1] == b"Vibrate:10;")
    await wait_for(
        lambda: b"Vibrate:5;" in nora_client.writes and b"Rotate:5;" in nora_client.writes
    )

    # a pattern for everyone: the first toy leads, the other follows
    item = lush.runtime_data.player.library.async_save(from_levels([10], 1000, name="Both"))
    result = await ask(type=f"{DOMAIN}/together/play", device_ids=ids, ids=[item.id])
    assert result["result"] == {"leader": ids[0]}
    await hass.async_block_till_done()
    assert hass.states.get(LUSH_PLAYER).attributes["group_members"] == [LUSH_PLAYER, NORA_PLAYER]
    assert hass.states.get(NORA_PLAYER).state == STATE_PLAYING

    # the orb again: the group breaks up, levels take over
    await ask(type=f"{DOMAIN}/together/level", device_ids=ids, share=1)
    await hass.async_block_till_done()
    assert hass.states.get(LUSH_PLAYER).attributes["group_members"] == []
    await wait_for(lambda: lush_client.writes[-1] == b"Vibrate:20;")

    await ask(type=f"{DOMAIN}/together/play", device_ids=ids, ids=[item.id])
    assert (await ask(type=f"{DOMAIN}/together/stop", device_ids=ids))["success"]
    await hass.async_block_till_done()
    assert hass.states.get(LUSH_PLAYER).state == STATE_IDLE
    assert hass.states.get(NORA_PLAYER).state == STATE_IDLE
    await wait_for(lambda: lush_client.writes[-1] == b"Vibrate:0;")

    missing = await ask(type=f"{DOMAIN}/together/play", device_ids=ids, ids=["nope"])
    assert not missing["success"]


async def test_together_members_regroup(
    hass: HomeAssistant, radio: FakeRadio, hass_ws_client
) -> None:
    """Ticking a toy out leaves the shared pattern; ticking it back joins it again."""
    from custom_components.lovense_wevibe.pattern_model import from_levels

    lush = await setup_toy(hass, radio)
    nora = await setup_toy(
        hass, radio, NORA, address=NORA_ADDRESS, model_key="A", adv_name="LVS-Nora"
    )
    lush_id, nora_id = _device_id(hass, LOVENSE_ADDRESS), _device_id(hass, NORA_ADDRESS)
    ws = await hass_ws_client(hass)

    async def ask(**message):
        await ws.send_json_auto_id(message)
        return await ws.receive_json()

    item = lush.runtime_data.player.library.async_save(from_levels([10] * 20, 1000, name="Long"))
    await ask(type=f"{DOMAIN}/together/play", device_ids=[lush_id, nora_id], ids=[item.id])
    lush_player, nora_player = lush.runtime_data.player, nora.runtime_data.player
    assert nora_player.leader is lush_player

    # the Nora out: it leaves and switches off, the Lush plays on
    await ask(type=f"{DOMAIN}/together/members", device_ids=[lush_id], removed=[nora_id])
    assert nora_player.leader is None
    assert lush_player.members == []
    assert lush_player.playing
    # and back in: it follows again
    await ask(type=f"{DOMAIN}/together/members", device_ids=[lush_id, nora_id], removed=[])
    assert nora_player.leader is lush_player

    # the leader out: the Nora takes the pattern over where it was
    lush_player.position_ms = 5_000
    await ask(type=f"{DOMAIN}/together/members", device_ids=[nora_id], removed=[lush_id])
    assert not lush_player.playing
    assert nora_player.playing
    assert nora_player.item is item
    assert nora_player.position_ms >= 5_000
    await nora_player.async_stop()
