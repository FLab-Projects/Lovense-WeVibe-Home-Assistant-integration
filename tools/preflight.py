#!/usr/bin/env python3
"""Pre-flight check: import every integration module against the running HA.

Run INSIDE the Home Assistant environment (container or venv), e.g.:

    docker exec homeassistant python /config/tools/preflight.py

Exits non-zero when any module fails to import; the traceback shows the
exact reason (same errors HA logs as "Error occurred loading flow/... ").
"""

from __future__ import annotations

import importlib
import sys
import traceback
from pathlib import Path

# Make custom_components importable both from the project root (tools/preflight.py)
# and from a flat copy dropped into HA's /config directory.
_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
sys.path.insert(0, str(_HERE.parent))

MODULES = [
    "custom_components.lovense_wevibe",
    "custom_components.lovense_wevibe.config_flow",
    "custom_components.lovense_wevibe.const",
    "custom_components.lovense_wevibe.device",
    "custom_components.lovense_wevibe.coordinator",
    "custom_components.lovense_wevibe.entity",
    "custom_components.lovense_wevibe.number",
    "custom_components.lovense_wevibe.sensor",
    "custom_components.lovense_wevibe.button",
    "custom_components.lovense_wevibe.services",
    "custom_components.lovense_wevibe.server",
    "custom_components.lovense_wevibe.diagnostics",
    "custom_components.lovense_wevibe.messages",
    "custom_components.lovense_wevibe.protocols",
    "custom_components.lovense_wevibe.lovense",
    "custom_components.lovense_wevibe.wevibe",
    "custom_components.lovense_wevibe.device_configs",
]


def runtime_checks() -> bool:
    """Run checks that need real HA objects, not just imports."""
    from homeassistant import config_entries

    from custom_components.lovense_wevibe.config_flow import ConfigFlow

    if config_entries.HANDLERS.get("lovense_wevibe") is not ConfigFlow:
        print("FAIL runtime: Buttplug ConfigFlow not registered in HANDLERS")
        return False
    print("OK   runtime: ConfigFlow registered in config_entries.HANDLERS")

    # Entity-service registration through the real EntityPlatform API.
    from homeassistant.helpers import entity_platform

    from custom_components.lovense_wevibe.services import register_services

    class FakePlatform:
        def __init__(self) -> None:
            self.registrations: list[str] = []

        def async_register_entity_service(self, name, schema, func, **kwargs):
            self.registrations.append(name)

    fake = FakePlatform()
    token = entity_platform.current_platform.set(fake)
    try:
        register_services(None)
    finally:
        entity_platform.current_platform.reset(token)
    if fake.registrations != ["vibrate_pattern", "vibrate_for"]:
        print(f"FAIL runtime: entity service registration got {fake.registrations}")
        return False
    print("OK   runtime: vibrate_pattern + vibrate_for registered")
    return True


def entity_checks() -> bool:
    """Verify entity-description/DeviceInfo kwargs against this HA version."""
    import inspect

    from homeassistant.components.button import ButtonEntityDescription
    from homeassistant.components.number import NumberEntityDescription, NumberMode
    from homeassistant.components.sensor import (
        SensorDeviceClass,
        SensorEntityDescription,
        SensorStateClass,
    )
    from homeassistant.const import PERCENTAGE, EntityCategory
    from homeassistant.helpers.device_registry import DeviceInfo
    from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

    try:
        # exactly the constructions the integration performs
        NumberEntityDescription(
            key="position",
            name="Position",
            icon="mdi:arrow-expand-vertical",
            native_min_value=0,
            native_max_value=100,
        )
        NumberEntityDescription(
            key="position_time",
            name="Position time",
            icon="mdi:clock-outline",
            native_min_value=0,
            native_max_value=30,
            native_step=0.5,
            native_unit_of_measurement="s",
        )
        SensorEntityDescription(key="battery", name="Battery", icon="mdi:battery")
        ButtonEntityDescription(key="stop", name="Stop", icon="mdi:stop")
        DeviceInfo(
            identifiers={("lovense_wevibe", "AA")},
            name="X",
            manufacturer="Lovense",
            model="Y",
            sw_version="1",
            connections={("bluetooth", "AA")},
        )
        assert NumberMode.SLIDER
        assert SensorDeviceClass.BATTERY
        assert SensorStateClass.MEASUREMENT
        assert EntityCategory.DIAGNOSTIC
        assert PERCENTAGE
        # HA 2026.x moved DataUpdateCoordinator to an explicit config_entry
        # keyword; our coordinator passes it (canary for further API drift).
        coordinator_params = inspect.signature(
            DataUpdateCoordinator.__init__
        ).parameters
        assert "config_entry" in coordinator_params

        # Real entity-service schema validation: HA auto-injects entity_id
        # into dict schemas; verify our vibrate_pattern schema passes it.
        from homeassistant.helpers import config_validation as cv

        from custom_components.lovense_wevibe.services import VIBRATE_PATTERN_SCHEMA

        service_schema = cv.make_entity_service_schema(VIBRATE_PATTERN_SCHEMA)
        validated = service_schema(
            {
                "entity_id": ["sensor.lovense_wevibe_aa_battery"],
                "pattern": "5,0,10",
                "step_time": 0.5,
            }
        )
        assert validated["pattern"] == "5,0,10"
        assert validated["step_time"] == 0.5
    except (TypeError, AssertionError, ValueError) as err:
        print(f"FAIL runtime: entity constructs incompatible: {err!r}")
        return False
    print("OK   runtime: entity descriptions + DeviceInfo construct against real HA")
    return True


def translation_checks() -> bool:
    """Verify entity translation keys against HA's own flattening."""
    import json
    from pathlib import Path

    from homeassistant.helpers.translation import recursive_flatten

    root = Path(__file__).resolve().parent.parent
    required = [
        "component.lovense_wevibe.entity.number.vibration.name",
        "component.lovense_wevibe.entity.sensor.battery.name",
        "component.lovense_wevibe.entity.binary_sensor.connected.name",
        "component.lovense_wevibe.entity.switch.pattern_output_rotation.name",
        "component.lovense_wevibe.entity.text.pattern_sequence.name",
        "component.lovense_wevibe.entity.button.save_preset.name",
    ]
    for lang in ("en", "ru"):
        path = root / "custom_components" / "lovense_wevibe" / "translations" / f"{lang}.json"
        data = json.loads(path.read_text())
        flat = recursive_flatten("component.lovense_wevibe.entity.", data["entity"])
        missing = [key for key in required if key not in flat]
        if missing:
            print(f"FAIL translations[{lang}]: missing {missing}")
            return False
    print("OK   entity translations resolve via real HA flattening (both languages)")
    return True


def brand_checks() -> bool:
    """Verify brand images exist where HA 2026.3+ serves them from."""
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    brand_dir = root / "custom_components" / "lovense_wevibe" / "brand"
    required = ("icon.png", "icon@2x.png", "logo.png", "logo@2x.png")
    missing = [name for name in required if not (brand_dir / name).is_file()]
    if missing:
        print(f"FAIL brand images: missing in {brand_dir}: {missing}")
        return False
    print("OK   brand images present (brand/ subfolder for HA 2026.3+)")
    return True


def main() -> int:
    failed = 0
    for name in MODULES:
        try:
            importlib.import_module(name)
        except Exception as err:  # noqa: BLE001 - report everything
            failed += 1
            print(f"FAIL {name}: {err!r}")
            traceback.print_exc()
            print()
        else:
            print(f"OK   {name}")
    if failed:
        print(f"{failed} module(s) failed to import")
        return 1
    if not runtime_checks():
        return 1
    if not entity_checks():
        return 1
    if not translation_checks():
        return 1
    if not brand_checks():
        return 1
    print("all modules import cleanly")
    return 0


if __name__ == "__main__":
    sys.exit(main())
