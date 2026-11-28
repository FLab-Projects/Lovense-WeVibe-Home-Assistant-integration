"""Translation files stay complete and consistent."""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

import pytest
import yaml

COMPONENT = Path(__file__).parent.parent / "custom_components" / "lovense_wevibe"
PLACEHOLDER = re.compile(r"\{(\w+)\}")


def _load(name: str) -> dict[str, Any]:
    return json.loads((COMPONENT / name).read_text(encoding="utf-8"))


def _flatten(tree: dict[str, Any], prefix: str = "") -> dict[str, str]:
    flat: dict[str, str] = {}
    for key, value in tree.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            flat.update(_flatten(value, path))
        else:
            flat[path] = value
    return flat


def test_english_matches_strings() -> None:
    assert _load("translations/en.json") == _load("strings.json")


TRANSLATIONS = sorted(
    path.name for path in (COMPONENT / "translations").glob("*.json") if path.name != "en.json"
)


@pytest.mark.parametrize("name", TRANSLATIONS)
def test_translation_is_complete(name: str) -> None:
    """Every language has every key, with the same {placeholders}."""
    english = _flatten(_load("strings.json"))
    translated = _flatten(_load(f"translations/{name}"))
    assert set(translated) == set(english)
    for key, text in english.items():
        assert set(PLACEHOLDER.findall(translated[key])) == set(PLACEHOLDER.findall(text)), key


def test_services_are_translated() -> None:
    services = yaml.safe_load((COMPONENT / "services.yaml").read_text(encoding="utf-8"))
    strings = _load("strings.json")["services"]
    icons = _load("icons.json")["services"]
    assert set(services) == set(strings) == set(icons)
    for name, service in services.items():
        assert set((service or {}).get("fields", {})) == set(strings[name].get("fields", {})), name


def test_entity_translation_keys_exist() -> None:
    entity = _load("strings.json")["entity"]
    source = "\n".join(path.read_text(encoding="utf-8") for path in COMPONENT.glob("*.py"))
    used = set(re.findall(r'_attr_translation_key = "(\w+)"', source))
    used |= {"vibration", "rotation", "oscillation", "air_level"}  # number.OUTPUT_KEYS
    known = {key for platform in entity.values() for key in platform}
    assert used <= known


@pytest.mark.parametrize("name", ["strings.json", *(f"translations/{n}" for n in TRANSLATIONS)])
def test_no_html_in_strings(name: str) -> None:
    """hassfest rejects anything that looks like a tag, e.g. <host>."""
    for key, text in _flatten(_load(name)).items():
        assert not re.search(r"<[^>]+>", text), (name, key)
