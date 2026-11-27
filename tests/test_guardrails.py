"""Guard-rail tests: keep community contributions (devices, patterns) safe.

These tests exist so that adding a device letter/variant or a pattern to the
built-in pack cannot silently break the integration — the exact scenarios a
contributor would touch first.
"""

from __future__ import annotations

import json
import random
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

VALID_OUTPUT_TYPES = {
    "vibrate",
    "rotate",
    "constrict",
    "oscillate",
    "hw_position_with_duration",
}


def test_device_configs_wellformed(ble_env):
    """Every brand config must be structurally valid (contributor safety)."""
    from custom_components.lovense_wevibe.device_configs import BRAND_CONFIGS

    for brand, cfg in BRAND_CONFIGS.items():
        devices = cfg.get("devices")
        assert isinstance(devices, dict) and devices, brand
        for key, dev in devices.items():
            assert isinstance(key, str) and key, brand
            assert isinstance(dev.get("name"), str) and dev["name"], (brand, key)
            outputs = dev.get("outputs")
            assert isinstance(outputs, list) and outputs, (brand, key)
            seen_indices: set[tuple[str, int]] = set()
            for out in outputs:
                assert out.get("type") in VALID_OUTPUT_TYPES, (brand, key, out)
                index = out.get("index")
                assert isinstance(index, int), (brand, key, out)
                low, high = out.get("range") or (0, 20)
                assert isinstance(low, int) and isinstance(high, int), (brand, key, out)
                assert low <= high, (brand, key, out)
                seen_indices.add((out["type"], index))
            # (type, index) pairs must be unique inside one device
            assert len(seen_indices) == len(outputs), (brand, key)
        for service_uuid in cfg.get("advertised_services", []):
            uuid.UUID(service_uuid)
        services = cfg.get("services", {})
        service_uuids = services if isinstance(services, dict) else [
            item["uuid"] for item in services
        ]
        for service_uuid in service_uuids:
            uuid.UUID(service_uuid)


def test_pattern_pack_wellformed():
    """The built-in pack: 100 unique 20-step 0-20 patterns."""
    pack = json.loads((ROOT / "patterns" / "community_pack.json").read_text())
    assert pack.get("version") == 1
    patterns = pack["patterns"]
    assert len(patterns) == 100
    names = [item["name"] for item in patterns]
    assert len(set(names)) == 100, "pattern names must be unique"
    for item in patterns:
        assert isinstance(item["name"], str) and item["name"]
        levels = item["levels"]
        assert len(levels) == 20, item["name"]
        assert all(isinstance(x, int) and 0 <= x <= 20 for x in levels), item["name"]


def test_protocols_total_and_safe():
    """Protocols never crash on arbitrary values; bad combos raise cleanly."""
    from custom_components.lovense_wevibe.lovense import (
        LovenseProtocol,
        LovenseProtocolError,
    )
    from custom_components.lovense_wevibe.wevibe import (
        WeVibe8BitProtocol,
        WeVibeChorusProtocol,
        WeVibeProtocol,
    )

    rng = random.Random(0)
    valid_combos = {
        "single": [("vibrate", 0)],
        "dual": [("vibrate", 0), ("vibrate", 1)],
        "max": [("vibrate", 0), ("constrict", 1)],
        "rotate": [("vibrate", 0), ("rotate", 1)],
        "mply": [("vibrate", 0), ("rotate", 1), ("oscillate", 0)],
        "stroker": [("oscillate", 0)],
    }
    def _def(types):
        return {
            "outputs": [
                {"type": t, "index": i, "range": [-20, 20] if t == "rotate" else [0, 20]}
                for i, t in enumerate(types)
            ]
        }

    defs = {
        "single": _def(["vibrate"]),
        "dual": _def(["vibrate", "vibrate"]),
        "max": _def(["vibrate", "constrict"]),
        "rotate": _def(["vibrate", "rotate"]),
        "mply": _def(["vibrate", "rotate", "oscillate"]),
        "stroker": _def(["oscillate"]),
    }
    for variant, combos in valid_combos.items():
        device_def = defs[variant]
        proto = LovenseProtocol(device_def)
        proto.variant = variant
        for _ in range(30):
            output_type, index = rng.choice(combos)
            commands = proto.set_output(output_type, index, float(rng.randint(-50, 50)))
            assert isinstance(commands, list) and commands, (variant, output_type)
            assert all(isinstance(cmd, bytes) and cmd for cmd in commands)
        stop = proto.stop_all()
        assert isinstance(stop, list) and all(isinstance(c, bytes) for c in stop)

    # an invalid output for the variant raises the protocol error, never a
    # ValueError/AttributeError
    proto = LovenseProtocol(defs["single"])
    proto.variant = "single"
    with pytest.raises(LovenseProtocolError):
        proto.set_output("rotate", 0, 5)

    # WeVibe family: any in-range value encodes to valid bytes
    device_def = {"outputs": [{"type": "vibrate", "index": 0, "range": [0, 15]}]}
    for cls in (WeVibeProtocol, WeVibe8BitProtocol, WeVibeChorusProtocol):
        protocol = cls(device_def, "Nova")
        for value in (0, 3, 15, 20, 99):
            commands = protocol.set_output("vibrate", 0, float(value))
            assert isinstance(commands, list) and commands
            assert all(isinstance(cmd, bytes) for cmd in commands)


async def test_storage_roundtrip_and_legacy_migration(ble_env):
    """Presets survive saves and the old-domain file migrates without loss."""
    from homeassistant.helpers.storage import Store

    from custom_components.lovense_wevibe.storage import ButtplugStore

    store = ButtplugStore(Store(None, 1, "lovense_wevibe"), Store(None, 1, "buttplug"))
    await store.save_presets("e1", [{"name": "A", "levels": [1, 2]}])
    await store.save_presets("e2", [{"name": "B", "levels": [3]}])
    assert await store.load_presets("e1") == [{"name": "A", "levels": [1, 2]}]
    assert await store.load_presets("e2") == [{"name": "B", "levels": [3]}]

    # legacy migration merges the old entry into the new store
    legacy = Store(None, 1, "buttplug")
    legacy.data = {"presets": {"e3": [{"name": "Old", "levels": [9]}]}}
    store2 = ButtplugStore(Store(None, 1, "lovense_wevibe"), legacy)
    assert await store2.load_presets("e3") == [{"name": "Old", "levels": [9]}]
    assert store2._store.data["presets"] == {"e3": [{"name": "Old", "levels": [9]}]}


async def test_modern_service_handlers_dispatch_per_entity(ble_env):
    """HA >= 2025.5 calls service handlers as func(entity, service_call)."""
    from types import SimpleNamespace

    from homeassistant.components.sensor import SensorEntityDescription

    from custom_components.lovense_wevibe import services as services_mod
    from custom_components.lovense_wevibe.coordinator import ButtplugCoordinator
    from custom_components.lovense_wevibe.sensor import ButtplugBatterySensor

    device = ble_env.ButtplugDevice(None, "AA:BB:CC:DD:EE:FF", "LVS-Nora")
    device._apply_definition("C")
    coordinator = ButtplugCoordinator(None, device)
    entity = ButtplugBatterySensor(
        coordinator,
        device,
        SensorEntityDescription(key="battery", translation_key="battery"),
    )

    pattern_calls: list = []
    device.async_run_pattern = lambda levels, step: pattern_calls.append((levels, step))
    await services_mod._handle_vibrate_pattern_entity(
        entity, SimpleNamespace(data={"pattern": "5,0", "step_time": 0.5})
    )
    assert pattern_calls == [([5, 0], 0.5)]

    vibrate_calls: list = []

    async def fake_vibrate_for(level, minutes):
        vibrate_calls.append((level, minutes))

    device.async_vibrate_for = fake_vibrate_for
    await services_mod._handle_vibrate_for_entity(
        entity, SimpleNamespace(data={"level": 10, "minutes": 2.0})
    )
    assert vibrate_calls == [(10, 2.0)]
