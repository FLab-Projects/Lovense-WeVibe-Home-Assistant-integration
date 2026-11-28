"""Brand detection and device definitions (pure logic, no HA imports).

Detection deliberately ignores generic GATT UUIDs (0xFFF0, Nordic UART):
thousands of unrelated BLE gadgets advertise them. A device is accepted only
by a brand-specific name, manufacturer data or Lovense's own UUID family.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
import fnmatch
from typing import Any

from .device_configs import BRAND_CONFIGS as GENERATED_CONFIGS
from .device_overrides import EXTRA_DEVICES
from .lovense import LovenseProtocol
from .protocols import ButtplugProtocol
from .wevibe import WeVibe8BitProtocol, WeVibeChorusProtocol, WeVibeProtocol

BRAND_LOVENSE = "lovense"
WEVIBE_BRANDS = ("wevibe", "wevibe-8bit", "wevibe-chorus")

#: suffix shared by every Lovense-specific GATT service UUID
LOVENSE_UUID_SUFFIX = "-4bd4-bbd5-a6920e4c5653"

#: WeVibe names too generic for automatic discovery (manual add only)
GENERIC_WEVIBE_NAMES = frozenset({"classic", "Classic", "Sync", "Wish", "Nova", "Wand", "Bond"})

_PROTOCOLS: dict[str, type[ButtplugProtocol]] = {
    "lovense": LovenseProtocol,
    "wevibe": WeVibeProtocol,
    "wevibe-8bit": WeVibe8BitProtocol,
    "wevibe-chorus": WeVibeChorusProtocol,
}

_MANUFACTURERS = {
    "lovense": "Lovense",
    "wevibe": "We-Vibe",
    "wevibe-8bit": "We-Vibe",
    "wevibe-chorus": "We-Vibe",
}


def _merge(
    generated: Mapping[str, dict[str, Any]], extra: Mapping[str, Mapping[str, dict[str, Any]]]
) -> dict[str, dict[str, Any]]:
    """Generated tables with this project's additions (device_overrides.py)."""
    merged = {brand: dict(config) for brand, config in generated.items()}
    for brand, devices in extra.items():
        config = merged[brand]
        config["devices"] = {**config["devices"], **devices}
        if brand in WEVIBE_BRANDS:  # WeVibe toys are recognised by name
            config["names"] = [*config["names"], *(n for n in devices if n not in config["names"])]
    return merged


#: every known model: Buttplug's tables plus device_overrides.py
BRAND_CONFIGS = _merge(GENERATED_CONFIGS, EXTRA_DEVICES)


def _lovense_config() -> dict[str, Any]:
    return BRAND_CONFIGS[BRAND_LOVENSE]


def is_lovense_advertisement(
    name: str | None,
    manufacturer_data: Mapping[int, bytes],
    service_uuids: Iterable[str],
) -> bool:
    """True when an advertisement belongs to a Lovense device."""
    config = _lovense_config()
    if name and any(fnmatch.fnmatchcase(name, pattern) for pattern in config["names"]):
        return True
    manufacturer = config["manufacturer"]
    data = manufacturer_data.get(manufacturer["company"])
    if data is not None and data.startswith(bytes(manufacturer["data"])):
        return True
    return any(uuid.lower().endswith(LOVENSE_UUID_SUFFIX) for uuid in service_uuids)


def detect_brand(
    name: str | None,
    manufacturer_data: Mapping[int, bytes],
    service_uuids: Iterable[str],
) -> str | None:
    """Brand of an advertisement, or None when it is not a supported toy."""
    if is_lovense_advertisement(name, manufacturer_data, service_uuids):
        return BRAND_LOVENSE
    if name:
        for brand in WEVIBE_BRANDS:
            if name in BRAND_CONFIGS[brand]["names"]:
                return brand
    return None


def manufacturer(brand: str) -> str:
    return _MANUFACTURERS.get(brand, "Lovense")


def definition(brand: str, model_key: str | None) -> dict[str, Any]:
    """Device definition (outputs, ranges) for a model; brand default if unknown."""
    config = BRAND_CONFIGS[brand]
    if model_key is not None and model_key in config["devices"]:
        return config["devices"][model_key]
    return config["defaults"]


def is_known_model(brand: str, model_key: str | None) -> bool:
    return model_key is not None and model_key in BRAND_CONFIGS[brand]["devices"]


def model_name(brand: str, model_key: str | None, adv_name: str | None) -> str:
    """Human readable model name."""
    if is_known_model(brand, model_key):
        return str(definition(brand, model_key)["name"])
    return adv_name or str(BRAND_CONFIGS[brand]["defaults"]["name"])


def create_protocol(brand: str, model_key: str | None) -> ButtplugProtocol:
    """Protocol handler for a brand and model."""
    model = model_key if is_known_model(brand, model_key) else None
    return _PROTOCOLS[brand](definition(brand, model), model, BRAND_CONFIGS[brand])


def outputs(brand: str, model_key: str | None) -> list[dict[str, Any]]:
    return list(definition(brand, model_key).get("outputs", []))


def has_battery(brand: str) -> bool:
    return create_protocol(brand, None).battery_request() is not None
