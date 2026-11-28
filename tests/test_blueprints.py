"""The shipped blueprints are valid and work with the integration."""

from __future__ import annotations

from pathlib import Path
import shutil

from homeassistant.components import persistent_notification
from homeassistant.components.automation.config import AUTOMATION_BLUEPRINT_SCHEMA
from homeassistant.components.blueprint import models
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from homeassistant.util.yaml import load_yaml_dict
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from .conftest import LOVENSE_ADDRESS, FakeRadio, setup_toy, wait_for

SOURCE = Path(__file__).parent.parent / "blueprints/automation/lovense_wevibe"
BLUEPRINTS = sorted(path.name for path in SOURCE.glob("*.yaml"))


@pytest.mark.parametrize("name", BLUEPRINTS)
def test_blueprint_is_valid(name: str) -> None:
    blueprint = models.Blueprint(
        load_yaml_dict(SOURCE / name),
        expected_domain="automation",
        schema=AUTOMATION_BLUEPRINT_SCHEMA,
    )
    assert blueprint.metadata["source_url"].endswith(
        f"/blueprints/automation/lovense_wevibe/{name}"
    )


async def _automation(hass: HomeAssistant, tmp_path: Path, name: str, inputs: dict) -> None:
    hass.config.config_dir = str(tmp_path)
    target = tmp_path / "blueprints/automation/lovense_wevibe"
    target.mkdir(parents=True, exist_ok=True)
    shutil.copy(SOURCE / name, target / name)
    assert await async_setup_component(
        hass,
        "automation",
        {
            "automation": {
                "id": name,
                "use_blueprint": {"path": f"lovense_wevibe/{name}", "input": inputs},
            }
        },
    )
    await hass.async_block_till_done()


def _device_id(hass: HomeAssistant) -> str:
    (device,) = dr.async_get(hass).async_get_devices(
        connections={(dr.CONNECTION_BLUETOOTH, LOVENSE_ADDRESS)}
    )
    return device.id


async def test_buzz_on_event(hass: HomeAssistant, radio: FakeRadio, tmp_path: Path) -> None:
    entry = await setup_toy(hass, radio)
    client = radio.client(LOVENSE_ADDRESS)
    hass.states.async_set("binary_sensor.doorbell", "off")
    await _automation(
        hass,
        tmp_path,
        "buzz_on_event.yaml",
        {
            "trigger_entity": "binary_sensor.doorbell",
            "toys": [_device_id(hass)],
            "level": 6,
            "pulses": 2,
        },
    )
    hass.states.async_set("binary_sensor.doorbell", "on")
    await hass.async_block_till_done()
    await wait_for(lambda: b"Vibrate:6;" in client.writes)
    # two pulses (two seconds), then it stops by itself
    await wait_for(lambda: not entry.runtime_data.player.playing, timeout=4)


async def test_emergency_stop(hass: HomeAssistant, radio: FakeRadio, tmp_path: Path) -> None:
    entry = await setup_toy(hass, radio)
    entry.runtime_data.player.async_play_sequence([10])
    hass.states.async_set("input_button.panic", "2026-01-01T00:00:00+00:00")
    await _automation(hass, tmp_path, "emergency_stop.yaml", {"entities": ["input_button.panic"]})
    hass.states.async_set("input_button.panic", "2026-01-01T00:00:05+00:00")
    await hass.async_block_till_done()
    await wait_for(lambda: not entry.runtime_data.player.playing)
    await wait_for(lambda: radio.client(LOVENSE_ADDRESS).writes[-1] == b"Vibrate:0;")


async def test_follow_while_on(hass: HomeAssistant, radio: FakeRadio, tmp_path: Path) -> None:
    entry = await setup_toy(hass, radio)
    hass.states.async_set("input_boolean.play", "off")
    hass.states.async_set("sensor.noise", "50")
    await _automation(
        hass,
        tmp_path,
        "follow_while_on.yaml",
        {
            "switch": "input_boolean.play",
            "source": "sensor.noise",
            "low": 0,
            "high": 100,
            "toys": [_device_id(hass)],
        },
    )
    hass.states.async_set("input_boolean.play", "on")
    await hass.async_block_till_done()
    await wait_for(lambda: entry.runtime_data.player.follow is not None)
    await wait_for(lambda: radio.client(LOVENSE_ADDRESS).writes[-1] == b"Vibrate:10;")
    hass.states.async_set("input_boolean.play", "off")
    await hass.async_block_till_done()
    await wait_for(lambda: not entry.runtime_data.player.playing)


async def test_low_battery(hass: HomeAssistant, radio: FakeRadio, tmp_path: Path) -> None:
    await setup_toy(hass, radio)
    assert await async_setup_component(hass, "persistent_notification", {})
    await _automation(
        hass,
        tmp_path,
        "low_battery.yaml",
        {"batteries": ["sensor.lovense_lush_battery"], "threshold": 20},
    )
    hass.states.async_set("sensor.lovense_lush_battery", "15", {"device_class": "battery"})
    await hass.async_block_till_done()
    notifications = persistent_notification._async_get_or_create_notifications(hass)
    notification = notifications["lovense_wevibe_battery"]
    assert notification["message"] == "Lovense Lush: 15 %"
    assert notification["title"] == "🔋 Lovense Lush"


# the automation's minute timer (template with now()) outlives the test
@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_wake_up_alarm(
    hass: HomeAssistant, radio: FakeRadio, tmp_path: Path, freezer
) -> None:
    entry = await setup_toy(hass, radio)
    player = entry.runtime_data.player
    # Wednesday 07:19:30; the alarm at 07:30 rises over 10 minutes from 07:20
    local = dt_util.parse_datetime("2026-11-25 07:19:30")
    freezer.move_to(local.replace(tzinfo=dt_util.get_default_time_zone()))
    await _automation(
        hass,
        tmp_path,
        "wake_up_alarm.yaml",
        {
            "wake_time": "07:30:00",
            "toys": [_device_id(hass)],
            "pattern": "10",
            "ramp_minutes": 10,
            "intensity": 60,
            "hold_minutes": 5,
        },
    )
    assert not player.playing
    freezer.tick(30)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    await wait_for(lambda: player.playing)
    assert player.intensity < 10  # a whisper first
    assert player.timer_ends is not None
    assert round((player.timer_ends - dt_util.utcnow()).total_seconds() / 60) == 15


async def test_voice_commands(hass: HomeAssistant, radio: FakeRadio, tmp_path: Path) -> None:
    entry = await setup_toy(hass, radio)
    player = entry.runtime_data.player
    client = radio.client(LOVENSE_ADDRESS)
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "conversation", {})
    await _automation(
        hass, tmp_path, "voice_commands.yaml", {"toy": _device_id(hass), "safety_minutes": 10}
    )

    async def say(text: str, language: str = "en") -> str:
        result = await hass.services.async_call(
            "conversation",
            "process",
            {"text": text, "language": language},
            blocking=True,
            return_response=True,
        )
        await hass.async_block_till_done()
        return result["response"]["speech"]["plain"]["speech"].strip()

    assert await say("vibration 50 percent") == "Vibration 50 %"
    await wait_for(lambda: b"Vibrate:10;" in client.writes)

    assert await say("вибрация на 25 процентов", "ru") == "Вибрация 25 %"
    await wait_for(lambda: client.writes[-1] == b"Vibrate:5;")

    assert (await say("play the pattern Pulse")).startswith("Playing")
    await wait_for(lambda: player.playing)

    assert await say("слабее", "ru") == "Мягче"
    await wait_for(lambda: entry.runtime_data.toy.power_scale == 0.85)

    assert await say("выключи игрушку через 20 минут", "ru") == "Выключу через 20 мин"
    assert player.timer_ends is not None

    assert await say("stop the toy") == "Stopped"
    await wait_for(lambda: not player.playing)
