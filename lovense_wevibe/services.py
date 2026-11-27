"""Entity services for the Buttplug integration."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import voluptuous as vol
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv

from .const import (
    DEFAULT_PATTERN_STEP,
    DOMAIN,
    SERVICE_VIBRATE_FOR,
    SERVICE_VIBRATE_PATTERN,
)
from .entity import ButtplugEntity

# Note: entity services inject their own entity_id selector; do not add one here.
VIBRATE_PATTERN_SCHEMA = {
    vol.Required("pattern"): cv.string,
    vol.Optional("step_time", default=DEFAULT_PATTERN_STEP): vol.All(
        vol.Coerce(float), vol.Range(min=0.05, max=30.0)
    ),
}


def _parse_pattern(pattern: str) -> list[int]:
    try:
        levels = [int(part.strip()) for part in pattern.split(",") if part.strip()]
    except ValueError as err:
        raise HomeAssistantError(
            f"pattern must be comma separated integers, got {pattern!r}"
        ) from err
    if not levels or any(level < 0 or level > 20 for level in levels):
        raise HomeAssistantError(
            f"pattern values must be within 0-20, got {pattern!r}"
        )
    return levels


async def _handle_vibrate_pattern(
    target: Any,
    service: cv.ServiceCall,
) -> None:
    """Play a software vibration pattern on the selected devices.

    pattern: comma separated levels 0-20, e.g. "5,0,5,0".
    step_time: seconds per step (default 0.5).
    """
    levels = _parse_pattern(service.data["pattern"])
    step = float(service.data["step_time"])
    devices = {
        entity.device
        for entity in target.entities
        if isinstance(entity, ButtplugEntity)
    }
    for device in devices:
        device.async_run_pattern(levels, step)


VIBRATE_FOR_SCHEMA = {
    vol.Required("level"): vol.All(int, vol.Range(min=0, max=20)),
    vol.Required("minutes"): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=720.0)),
}


async def _handle_vibrate_for(
    target: Any,
    service: cv.ServiceCall,
) -> None:
    """Legacy contract (HA < 2025.5): target carries .entities."""
    level = int(service.data["level"])
    minutes = float(service.data["minutes"])
    devices = {
        entity.device
        for entity in target.entities
        if isinstance(entity, ButtplugEntity)
    }
    for device in devices:
        await device.async_vibrate_for(level, minutes)


async def _handle_vibrate_pattern_entity(
    entity: ButtplugEntity, service: cv.ServiceCall
) -> None:
    """Modern contract (HA >= 2025.5): dispatched once per entity."""
    levels = _parse_pattern(service.data["pattern"])
    step = float(service.data["step_time"])
    entity.device.async_run_pattern(levels, step)


async def _handle_vibrate_for_entity(
    entity: ButtplugEntity, service: cv.ServiceCall
) -> None:
    """Modern contract (HA >= 2025.5): dispatched once per entity."""
    await entity.device.async_vibrate_for(
        int(service.data["level"]), float(service.data["minutes"])
    )


def register_services(
    hass: HomeAssistant,
    platform_provider: Callable[[], Any] | None = None,
) -> None:
    """Register the entity services (called from the sensor platform setup).

    New HA (2025.5+) registers entity services through the current
    EntityPlatform; older HA had a module-level helper in
    helpers.entity_platform. Both paths are supported so the package itself
    never depends on a version-specific import at module level.
    """
    try:
        from homeassistant.helpers import entity_platform

        get_current = platform_provider or entity_platform.async_get_current_platform
        platform = get_current()
    except (ImportError, AttributeError, RuntimeError):
        # Older HA (< 2025.5): module-level registration, scoped to sensors.
        from homeassistant.helpers.entity_platform import (
            async_register_entity_service,
        )

        async_register_entity_service(
            hass,
            DOMAIN,
            SERVICE_VIBRATE_PATTERN,
            VIBRATE_PATTERN_SCHEMA,
            _handle_vibrate_pattern,
            platform="sensor",
        )
        async_register_entity_service(
            hass,
            DOMAIN,
            SERVICE_VIBRATE_FOR,
            VIBRATE_FOR_SCHEMA,
            _handle_vibrate_for,
            platform="sensor",
        )
        return
    platform.async_register_entity_service(
        SERVICE_VIBRATE_PATTERN,
        VIBRATE_PATTERN_SCHEMA,
        _handle_vibrate_pattern_entity,
    )
    platform.async_register_entity_service(
        SERVICE_VIBRATE_FOR,
        VIBRATE_FOR_SCHEMA,
        _handle_vibrate_for_entity,
    )
