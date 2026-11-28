"""The shipped blueprints are valid and work with the integration."""

from __future__ import annotations

from pathlib import Path
import shutil

from homeassistant.components.automation.config import AUTOMATION_BLUEPRINT_SCHEMA
from homeassistant.components.blueprint import models
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
from homeassistant.util.yaml import load_yaml_dict
import pytest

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
