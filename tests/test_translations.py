"""Regression tests: entity translation keys must match HA's lookup format.

HA 2026.x resolves an entity name as:
    component.<domain>.entity.<platform_domain>.<translation_key>.name
where platform_domain is number/sensor/button/select/binary_sensor/switch/text
and the translations are loaded from custom_components/lovense_wevibe/translations.
The flat (legacy) form is kept for older HA versions.
"""

from __future__ import annotations

import json
from pathlib import Path

#: translation_key -> platform domain that creates the entity
KEY_PLATFORM = {
    "vibration": "number",
    "rotation": "number",
    "oscillation": "number",
    "air_level": "number",
    "position": "number",
    "position_time": "number",
    "pattern_intensity": "number",
    "pattern_speed": "number",
    "pattern_smoothness": "number",
    "battery": "sensor",
    "model": "sensor",
    "firmware": "sensor",
    "stop": "button",
    "power_off": "button",
    "save_preset": "button",
    "preset": "select",
    "pattern_mode": "select",
    "preset_pattern": "select",
    "connected": "binary_sensor",
    "pattern_output_vibration": "switch",
    "pattern_output_rotation": "switch",
    "pattern_output_air": "switch",
    "pattern_output_oscillation": "switch",
    "pattern_sequence": "text",
    "pattern_player": "media_player",
}

ROOT = Path(__file__).resolve().parent.parent
TRANSLATIONS = ROOT / "custom_components" / "lovense_wevibe" / "translations"


def _load(lang: str) -> dict:
    return json.loads((TRANSLATIONS / f"{lang}.json").read_text())


def _flatten(entity: dict) -> dict[str, str]:
    """Flatten like HA's recursive_flatten (prefix 'component.lovense_wevibe.entity.')."""
    result: dict[str, str] = {}

    def walk(node, path):
        if isinstance(node, dict):
            for key, value in node.items():
                walk(value, f"{path}{key}.")
        else:
            result[path[:-1]] = node

    walk(entity, "component.lovense_wevibe.entity.")
    return result


def test_every_entity_key_resolves_in_both_languages() -> None:
    for lang in ("en", "ru"):
        flat = _flatten(_load(lang)["entity"])
        for key, platform in KEY_PLATFORM.items():
            flat_key = f"component.lovense_wevibe.entity.{key}.name"
            nested_key = f"component.lovense_wevibe.entity.{platform}.{key}.name"
            assert flat_key in flat, f"{lang}: missing {flat_key}"
            assert nested_key in flat, f"{lang}: missing {nested_key}"
            assert isinstance(flat[flat_key], str) and flat[flat_key]
            assert flat[flat_key] == flat[nested_key]


def test_select_state_keys_resolve() -> None:
    preset_states = {"stop", *(f"pattern_{n}" for n in range(1, 11))}
    mode_states = {"off", "wave", "pulse", "ramp", "random", "custom", "random_preset"}
    for lang in ("en", "ru"):
        flat = _flatten(_load(lang)["entity"])
        for state in preset_states:
            nested = f"component.lovense_wevibe.entity.select.preset.state.{state}"
            assert nested in flat, f"{lang}: missing {nested}"
        for state in mode_states:
            nested = f"component.lovense_wevibe.entity.select.pattern_mode.state.{state}"
            assert nested in flat, f"{lang}: missing {nested}"


def test_translation_files_are_valid_json() -> None:
    for lang in ("en", "ru"):
        data = _load(lang)
        assert "entity" in data
        assert "config" in data or lang == "en"  # en lives in strings.json
