"""Guard rails for contributions: device tables, the pattern pack, protocols.

Adding a model letter, a WeVibe name or a pattern must not be able to break
the integration silently; these are the files contributors touch first.
"""

from __future__ import annotations

import json
from pathlib import Path
import random
import uuid

import pytest

from custom_components.lovense_wevibe import catalog
from custom_components.lovense_wevibe.catalog import BRAND_CONFIGS, _merge
from custom_components.lovense_wevibe.protocols import ButtplugProtocolError

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_TYPES = {"vibrate", "rotate", "constrict", "oscillate", "hw_position_with_duration"}


@pytest.mark.parametrize("brand", sorted(BRAND_CONFIGS))
def test_device_tables_wellformed(brand: str) -> None:
    config = BRAND_CONFIGS[brand]
    assert config["devices"]
    for key, device in [("defaults", config["defaults"]), *config["devices"].items()]:
        assert device["name"], (brand, key)
        pairs = {(output["type"], output["index"]) for output in device["outputs"]}
        assert len(pairs) == len(device["outputs"]), (brand, key)
        for output in device["outputs"]:
            assert output["type"] in OUTPUT_TYPES, (brand, key, output)
            low, high = output.get("range") or (0, 20)
            assert isinstance(low, int)
            assert isinstance(high, int)
            assert low <= high
    for service_uuid in [*config["advertised_services"], *config["services"]]:
        uuid.UUID(service_uuid)


@pytest.mark.parametrize(
    ("brand", "model"),
    [(brand, model) for brand, cfg in BRAND_CONFIGS.items() for model in cfg["devices"]],
)
def test_every_model_encodes_any_value(brand: str, model: str) -> None:
    """Arbitrary values never crash an encoder; every output has a command."""
    protocol = catalog.create_protocol(brand, model)
    rng = random.Random(f"{brand}-{model}")
    outputs = [
        o for o in protocol.definition["outputs"] if o["type"] != "hw_position_with_duration"
    ]
    for _ in range(25):
        output = rng.choice(outputs)
        commands = protocol.set_output(output["type"], output["index"], rng.randint(-50, 50))
        assert commands
        assert all(isinstance(command, bytes) and command for command in commands)
    assert all(isinstance(command, bytes) for command in protocol.stop_all())


def test_wrong_output_raises_protocol_error() -> None:
    with pytest.raises(ButtplugProtocolError):
        catalog.create_protocol("lovense", "S").set_output("constrict", 0, 1)
    with pytest.raises(ButtplugProtocolError):
        catalog.create_protocol("wevibe", "Bloom").set_output("oscillate", 0, 1)


def test_pattern_pack_wellformed() -> None:
    pack = json.loads(
        (ROOT / "custom_components" / "lovense_wevibe" / "pattern_pack.json").read_text(
            encoding="utf-8"
        )
    )
    assert pack["version"] == 1
    names = [item["name"] for item in pack["patterns"]]
    assert len(names) == len(set(names)) == 100
    for item in pack["patterns"]:
        assert len(item["levels"]) == 20, item["name"]
        assert all(isinstance(level, int) and 0 <= level <= 20 for level in item["levels"])


def test_overrides_merge_over_generated_tables() -> None:
    generated = {
        "lovense": {"devices": {"A": {"name": "Old"}}, "names": ["LVS-*"]},
        "wevibe": {"devices": {}, "names": ["Bloom"]},
    }
    merged = _merge(
        generated,
        {
            "lovense": {"A": {"name": "Fixed"}, "XY": {"name": "New"}},
            "wevibe": {"Glow": {"name": "G"}},
        },
    )
    assert merged["lovense"]["devices"]["A"]["name"] == "Fixed"
    assert "XY" in merged["lovense"]["devices"]
    assert merged["lovense"]["names"] == ["LVS-*"]  # Lovense: found by its UUIDs / name prefix
    assert merged["wevibe"]["names"] == ["Bloom", "Glow"]
    assert generated["lovense"]["devices"]["A"]["name"] == "Old"  # source untouched


def test_supported_devices_list_is_current() -> None:
    """SUPPORTED_DEVICES.md is generated: python3 tools/generate_supported_devices.py"""
    from tools.generate_supported_devices import render

    assert (ROOT / "SUPPORTED_DEVICES.md").read_text(encoding="utf-8") == render()
