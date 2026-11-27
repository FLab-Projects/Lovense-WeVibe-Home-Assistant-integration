"""Switches: per-output participation in generated patterns."""

from __future__ import annotations

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DATA_KEY
from .coordinator import ButtplugCoordinator
from .device import ButtplugDevice
from .entity import ButtplugEntity

#: pattern-capable output types -> translation keys / switch icons
_PATTERN_OUTPUT_KEYS = {
    "vibrate": "pattern_output_vibration",
    "rotate": "pattern_output_rotation",
    "constrict": "pattern_output_air",
    "oscillate": "pattern_output_oscillation",
}


class ButtplugPatternOutputSwitch(ButtplugEntity, SwitchEntity):
    """Toggles one output's participation in the generated pattern loop."""

    _attr_is_on = True

    def __init__(
        self,
        coordinator: ButtplugCoordinator,
        device: ButtplugDevice,
        output_type: str,
        entity_description: SwitchEntityDescription,
    ) -> None:
        super().__init__(coordinator, device)
        self._output_type = output_type
        self.entity_description = entity_description
        self._attr_unique_id = f"{device.address}_pattern_{output_type}"

    async def async_turn_on(self, **kwargs) -> None:
        self.device.set_pattern_output_enabled(self._output_type, True)
        self._attr_is_on = True
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs) -> None:
        self.device.set_pattern_output_enabled(self._output_type, False)
        self._attr_is_on = False
        self.async_write_ha_state()


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up one switch per pattern-capable output."""
    data: dict = hass.data[DATA_KEY][entry.entry_id]
    device: ButtplugDevice = data["device"]
    coordinator: ButtplugCoordinator = data["coordinator"]

    entities: list[ButtplugPatternOutputSwitch] = []
    for output_type, _index, _high in device.pattern_outputs():
        key = _PATTERN_OUTPUT_KEYS.get(output_type)
        if key is None:
            continue
        entities.append(
            ButtplugPatternOutputSwitch(
                coordinator,
                device,
                output_type,
                SwitchEntityDescription(
                    key=key,
                    translation_key=key,
                ),
            )
        )
    async_add_entities(entities)
