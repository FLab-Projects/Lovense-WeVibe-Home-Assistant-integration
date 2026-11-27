"""Number entities: one slider per supported output feature."""

from __future__ import annotations

from homeassistant.components.number import (
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import DATA_KEY
from .coordinator import ButtplugCoordinator
from .device import ButtplugDevice
from .entity import ButtplugEntity

#: output types -> translation keys (entity names come from translations)
_OUTPUT_KEYS = {
    "vibrate": "vibration",
    "oscillate": "oscillation",
    "rotate": "rotation",
    "constrict": "air_level",
}

#: variants that expose plain outputs
_OUTPUT_VARIANTS = {"single", "dual", "max", "rotate", "mply", "stroker"}

POSITION_TIME_MAX = 30.0


def build_number_entities(
    device: ButtplugDevice,
) -> list[tuple[str, dict | None, NumberEntityDescription]]:
    """Plan number entities for the identified device (pure, no HA calls).

    Returns (kind, output, description) tuples where kind is "output",
    "position" or "position_time".
    """
    if device.protocol.variant not in _OUTPUT_VARIANTS:
        return []

    outputs = [
        output
        for output in device.definition.get("outputs", [])
        if output["type"] in _OUTPUT_KEYS or output["type"] == "hw_position_with_duration"
    ]
    entries: list[tuple[str, dict | None, NumberEntityDescription]] = []
    for output in outputs:
        output_type = output["type"]
        if output_type == "hw_position_with_duration":
            entries.append(
                (
                    "position",
                    output,
                    NumberEntityDescription(
                        key="position",
                        translation_key="position",
                        icon="mdi:arrow-expand-vertical",
                        native_min_value=0,
                        native_max_value=100,
                    ),
                )
            )
            continue
        entries.append(
            (
                "output",
                output,
                NumberEntityDescription(
                    key=f"{output_type}_{output['index']}",
                    translation_key=_OUTPUT_KEYS[output_type],
                    icon="mdi:vibrate",
                ),
            )
        )

    if any(output["type"] == "hw_position_with_duration" for output in outputs):
        entries.append(
            (
                "position_time",
                None,
                NumberEntityDescription(
                    key="position_time",
                    translation_key="position_time",
                    icon="mdi:clock-outline",
                    native_min_value=0,
                    native_max_value=POSITION_TIME_MAX,
                    native_step=0.5,
                    native_unit_of_measurement="s",
                ),
            )
        )

    if device.supports_generated_patterns():
        max_level = device.max_vibrate_level() or 20
        entries.append(
            (
                "pattern_intensity",
                None,
                NumberEntityDescription(
                    key="pattern_intensity",
                    translation_key="pattern_intensity",
                    icon="mdi:sine-wave",
                    native_min_value=1,
                    native_max_value=max_level,
                ),
            )
        )
        entries.append(
            (
                "pattern_speed",
                None,
                NumberEntityDescription(
                    key="pattern_speed",
                    translation_key="pattern_speed",
                    icon="mdi:clock-outline",
                    native_min_value=0.2,
                    native_max_value=5.0,
                    native_step=0.1,
                    native_unit_of_measurement="s",
                ),
            )
        )
        entries.append(
            (
                "pattern_smoothness",
                None,
                NumberEntityDescription(
                    key="pattern_smoothness",
                    translation_key="pattern_smoothness",
                    icon="mdi:chart-bell-curve",
                    native_min_value=0,
                    native_max_value=100,
                    native_step=5,
                    native_unit_of_measurement="%",
                ),
            )
        )
    return entries


class ButtplugNumber(ButtplugEntity, NumberEntity, RestoreEntity):
    """Slider bound to one output feature of a device."""

    _attr_mode = NumberMode.SLIDER
    _attr_native_step = 1.0

    def __init__(
        self,
        coordinator: ButtplugCoordinator,
        device: ButtplugDevice,
        output: dict,
        entity_description: NumberEntityDescription,
    ) -> None:
        super().__init__(coordinator, device)
        self._output = output
        low, high = output["range"] or (0, 20)
        self.entity_description = entity_description
        # multi-output suffix ("Вибрация 2") via translation placeholder
        count = sum(
            1
            for item in device.definition.get("outputs", [])
            if item["type"] == output["type"]
        )
        self._attr_translation_placeholders = {
            "index": f" {int(output['index']) + 1}" if count > 1 else ""
        }
        if output["type"] == "rotate":
            # signed range: cap magnitude symmetrically by the user limit
            self._attr_native_min_value = float(max(low, -device.max_level))
            self._attr_native_max_value = float(min(high, device.max_level))
        else:
            self._attr_native_min_value = float(low)
            self._attr_native_max_value = float(min(high, device.max_level))
        self._attr_unique_id = f"{device.address}_{output['type']}_{output['index']}"

        self._current: float = 0.0

    @property
    def native_value(self) -> float:
        """Current level, so cards show the value instead of a dash."""
        return self._current

    async def async_added_to_hass(self) -> None:
        """Restore the last value and react to stop/power-off."""
        await super().async_added_to_hass()
        self._unregister_stop = self.device.add_stop_listener(self._on_stop)
        if (last_state := await self.async_get_last_state()) is not None:
            try:
                self._current = float(last_state.state)
            except (TypeError, ValueError):
                pass
            self.async_write_ha_state()

    async def async_will_remove_from_hass(self) -> None:
        if self._unregister_stop is not None:
            self._unregister_stop()
        await super().async_will_remove_from_hass()

    def _on_stop(self, output_type: str | None) -> None:
        if output_type is not None and output_type != self._output["type"]:
            return
        if self._current != 0.0:
            self._current = 0.0
            self.async_write_ha_state()

    async def async_set_native_value(self, value: float) -> None:
        """Change the value on the device."""
        await self.device.async_set_output(
            self._output["type"], int(self._output["index"]), value
        )
        self._current = value
        self.async_write_ha_state()


class ButtplugPositionNumber(ButtplugEntity, NumberEntity, RestoreEntity):
    """Linear position of a stroker (0-100)."""

    _attr_mode = NumberMode.SLIDER
    _attr_native_min_value = 0.0
    _attr_native_max_value = 100.0
    _attr_native_step = 1.0

    def __init__(
        self,
        coordinator: ButtplugCoordinator,
        device: ButtplugDevice,
        entity_description: NumberEntityDescription,
    ) -> None:
        super().__init__(coordinator, device)
        self.entity_description = entity_description
        self._attr_unique_id = f"{device.address}_position"

        self._current: float = 0.0

    @property
    def native_value(self) -> float:
        return self._current

    async def async_set_native_value(self, value: float) -> None:
        await self.device.async_set_position(value)
        self._current = value
        self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._unregister_stop = self.device.add_stop_listener(self._on_stop)
        if (last_state := await self.async_get_last_state()) is not None:
            try:
                restored = float(last_state.state)
            except (TypeError, ValueError):
                restored = self._default_for_kind(self._kind)
            self._current = restored
            # keep the device config in sync with the restored UI value
            if self._kind == "pattern_intensity":
                self.device.set_pattern_intensity(restored)
            elif self._kind == "pattern_speed":
                self.device.set_pattern_speed(restored)
            else:
                self.device.set_pattern_smoothness(restored)
            self.async_write_ha_state()

    async def async_will_remove_from_hass(self) -> None:
        if self._unregister_stop is not None:
            self._unregister_stop()
        await super().async_will_remove_from_hass()

    def _on_stop(self, output_type: str | None) -> None:
        if self._current != 0.0:
            self._current = 0.0
            self.async_write_ha_state()


class ButtplugPositionTimeNumber(ButtplugEntity, NumberEntity, RestoreEntity):
    """Seconds used for a stroker position move (0 = instant)."""

    _attr_mode = NumberMode.SLIDER
    _attr_native_min_value = 0.0
    _attr_native_max_value = POSITION_TIME_MAX
    _attr_native_step = 0.5
    _attr_native_unit_of_measurement = "s"

    def __init__(
        self,
        coordinator: ButtplugCoordinator,
        device: ButtplugDevice,
        entity_description: NumberEntityDescription,
    ) -> None:
        super().__init__(coordinator, device)
        self.entity_description = entity_description
        self._attr_unique_id = f"{device.address}_position_time"

        self._current: float = 0.0

    @property
    def native_value(self) -> float:
        return self._current

    async def async_set_native_value(self, value: float) -> None:
        self.device.async_set_position_time(value)
        self._current = value
        self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._unregister_stop = self.device.add_stop_listener(self._on_stop)
        if (last_state := await self.async_get_last_state()) is not None:
            try:
                self._current = float(last_state.state)
            except (TypeError, ValueError):
                pass
            self.async_write_ha_state()

    async def async_will_remove_from_hass(self) -> None:
        if self._unregister_stop is not None:
            self._unregister_stop()
        await super().async_will_remove_from_hass()

    def _on_stop(self, output_type: str | None) -> None:
        if self._current != 0.0:
            self._current = 0.0
            self.async_write_ha_state()


class ButtplugPatternNumber(ButtplugEntity, NumberEntity, RestoreEntity):
    """Generated-pattern parameter (intensity/speed/smoothness)."""

    _attr_mode = NumberMode.SLIDER

    @staticmethod
    def _default_for_kind(kind: str) -> float:
        if kind == "pattern_intensity":
            return 10.0
        if kind == "pattern_speed":
            return 1.0
        return 50.0

    def __init__(
        self,
        coordinator: ButtplugCoordinator,
        device: ButtplugDevice,
        entity_description: NumberEntityDescription,
        kind: str,
    ) -> None:
        super().__init__(coordinator, device)
        self._kind = kind
        self.entity_description = entity_description
        self._attr_native_min_value = getattr(
            entity_description, "native_min_value", None
        ) or 0.0
        self._attr_native_max_value = getattr(
            entity_description, "native_max_value", None
        ) or 100.0
        self._attr_native_step = getattr(entity_description, "native_step", None) or 1.0
        self._attr_native_unit_of_measurement = getattr(
            entity_description, "native_unit_of_measurement", None
        )
        self._attr_unique_id = f"{device.address}_{kind}"

        self._current: float = self._default_for_kind(kind)

    @property
    def native_value(self) -> float:
        return self._current

    async def async_set_native_value(self, value: float) -> None:
        if self._kind == "pattern_intensity":
            self.device.set_pattern_intensity(value)
        elif self._kind == "pattern_speed":
            self.device.set_pattern_speed(value)
        else:
            self.device.set_pattern_smoothness(value)
        self._current = value
        self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._unregister_stop = self.device.add_stop_listener(self._on_stop)
        if (last_state := await self.async_get_last_state()) is not None:
            try:
                self._current = float(last_state.state)
            except (TypeError, ValueError):
                pass
            self.async_write_ha_state()

    async def async_will_remove_from_hass(self) -> None:
        if self._unregister_stop is not None:
            self._unregister_stop()
        await super().async_will_remove_from_hass()

    def _on_stop(self, output_type: str | None) -> None:
        default = self._default_for_kind(self._kind)
        if self._current != default:
            self._current = default
            self.async_write_ha_state()


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up number entities from the identified device definition."""
    data: dict = hass.data[DATA_KEY][entry.entry_id]
    device: ButtplugDevice = data["device"]
    coordinator: ButtplugCoordinator = data["coordinator"]

    entities: list[ButtplugEntity] = []
    for kind, output, description in build_number_entities(device):
        if kind == "output":
            entities.append(ButtplugNumber(coordinator, device, output, description))
        elif kind == "position":
            entities.append(ButtplugPositionNumber(coordinator, device, description))
        elif kind == "position_time":
            entities.append(ButtplugPositionTimeNumber(coordinator, device, description))
        else:
            entities.append(
                ButtplugPatternNumber(coordinator, device, description, kind)
            )
    async_add_entities(entities)
