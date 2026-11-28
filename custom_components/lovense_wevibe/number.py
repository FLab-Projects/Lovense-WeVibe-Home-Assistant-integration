"""Number entities: output levels, stroker position and pattern parameters."""

from __future__ import annotations

from collections.abc import Callable

from homeassistant.components.number import NumberEntity, NumberMode, RestoreNumber
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import toy as toy_module
from .entity import ToyEntity, not_connected_error
from .pattern_player import DEFAULT_INTENSITY, DEFAULT_SMOOTHNESS, DEFAULT_TEMPO
from .protocols import ButtplugProtocolError
from .runtime import ToyConfigEntry, ToyRuntime
from .toy import ToyNotConnectedError

PARALLEL_UPDATES = 0

#: output type -> translation key
OUTPUT_KEYS = {
    "vibrate": "vibration",
    "oscillate": "oscillation",
    "rotate": "rotation",
    "constrict": "air_level",
}

#: output type -> translation key of its power in patterns
POWER_KEYS = {
    "vibrate": "pattern_power_vibration",
    "rotate": "pattern_power_rotation",
    "constrict": "pattern_power_air",
    "oscillate": "pattern_power_oscillation",
}

POSITION_TIME_MAX = 30.0


class ToyOutputNumber(ToyEntity, NumberEntity):
    """Level of one output. Not restored: the toy always starts at 0."""

    _attr_mode = NumberMode.SLIDER
    _attr_native_step = 1

    def __init__(self, runtime: ToyRuntime, output_type: str, index: int, count: int) -> None:
        super().__init__(runtime, f"{output_type}_{index}")
        self._output_type = output_type
        self._index = index
        self._attr_translation_key = OUTPUT_KEYS[output_type]
        self._attr_translation_placeholders = {"index": f" {index + 1}" if count > 1 else ""}
        low, high = self.toy.user_range(output_type, index)
        self._attr_native_min_value = low
        self._attr_native_max_value = high

    @property
    def native_value(self) -> float:
        return self.toy.requested_level(self._output_type, self._index)

    async def async_set_native_value(self, value: float) -> None:
        # static control and patterns are mutually exclusive
        self.player.async_stop_patterns()
        try:
            self.toy.async_set_level(self._output_type, self._index, value)
        except ToyNotConnectedError as err:
            raise not_connected_error(err) from err


class ToyPositionNumber(ToyEntity, NumberEntity):
    """Linear position of a stroker (0-100)."""

    _attr_mode = NumberMode.SLIDER
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_translation_key = "position"

    def __init__(self, runtime: ToyRuntime) -> None:
        super().__init__(runtime, "position")

    @property
    def native_value(self) -> float:
        return self.toy.requested_position

    async def async_set_native_value(self, value: float) -> None:
        try:
            self.toy.async_set_position(value)
        except (ToyNotConnectedError, ButtplugProtocolError) as err:
            raise not_connected_error() from err


class ToySettingNumber(ToyEntity, RestoreNumber):
    """A restored setting (position time, pattern parameters)."""

    _attr_mode = NumberMode.SLIDER

    def __init__(
        self,
        runtime: ToyRuntime,
        key: str,
        *,
        minimum: float,
        maximum: float,
        step: float,
        default: float | Callable[[], float],
        unit: str | None = None,
        category: EntityCategory | None = None,
        translation_key: str | None = None,
    ) -> None:
        super().__init__(runtime, key)
        self._key = key
        self._default = default
        self._attr_translation_key = translation_key or key
        self._attr_native_min_value = minimum
        self._attr_native_max_value = maximum
        self._attr_native_step = step
        self._attr_native_unit_of_measurement = unit
        self._attr_entity_category = category

    @property
    def available(self) -> bool:
        return True  # settings can be changed while the toy is off

    @property
    def native_value(self) -> float:
        player = self.player
        values = {
            "position_time": self.toy.position_time_s,
            "pattern_intensity": player.intensity,
            "pattern_tempo": player.tempo,
            "pattern_smoothness": player.smoothness,
            "music_delay": player.music_delay_ms,
            "start_level": round(self.toy.start_level * 100),
        }
        if self._key.startswith("pattern_power_"):
            kind = self._key.removeprefix("pattern_power_")
            return round(player.output_gain.get(kind, 1.0) * 100)
        return values[self._key]

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        data = await self.async_get_last_number_data()
        value = data.native_value if data is not None else None
        default = self._default() if callable(self._default) else self._default
        self._apply(default if value is None else value)

    async def async_set_native_value(self, value: float) -> None:
        self._apply(value)
        self.async_write_ha_state()

    def _apply(self, value: float) -> None:
        value = max(self._attr_native_min_value, min(self._attr_native_max_value, value))
        if self._key == "position_time":
            self.toy.position_time_s = value
        elif self._key == "pattern_intensity":
            self.player.async_set_intensity(value)
        elif self._key == "pattern_tempo":
            self.player.async_set_tempo(value)
        elif self._key == "music_delay":
            self.player.async_set_music_delay(value)
        elif self._key == "start_level":
            self.toy.async_set_start_level(value / 100)
        elif self._key.startswith("pattern_power_"):
            self.player.async_set_output_gain(self._key.removeprefix("pattern_power_"), value)
        else:
            self.player.async_set_smoothness(value)


def _pattern_kinds(runtime: ToyRuntime) -> list[str]:
    kinds = sorted({output[0] for output in runtime.player.pattern_outputs()})
    return [kind for kind in kinds if kind in POWER_KEYS] if len(kinds) > 1 else []


def build_entities(runtime: ToyRuntime) -> list[NumberEntity]:
    toy = runtime.toy
    entities: list[NumberEntity] = []
    for output in toy.level_outputs:
        output_type = output["type"]
        if output_type not in OUTPUT_KEYS:
            continue
        count = sum(1 for item in toy.level_outputs if item["type"] == output_type)
        entities.append(ToyOutputNumber(runtime, output_type, int(output["index"]), count))

    if toy.supports_position:
        entities.append(ToyPositionNumber(runtime))
        entities.append(
            ToySettingNumber(
                runtime,
                "position_time",
                minimum=0,
                maximum=POSITION_TIME_MAX,
                step=0.5,
                default=0,
                unit=UnitOfTime.SECONDS,
                category=EntityCategory.CONFIG,
            )
        )

    if any(output["type"] in OUTPUT_KEYS for output in toy.level_outputs):
        entities.append(
            ToySettingNumber(
                runtime,
                "start_level",
                minimum=0,
                maximum=50,
                step=5,
                # read at restore time, so tests can switch the curve off
                default=lambda: round(toy_module.DEFAULT_START_LEVEL * 100),
                unit=PERCENTAGE,
                category=EntityCategory.CONFIG,
            )
        )

    if runtime.player.supported:
        entities += [
            ToySettingNumber(
                runtime,
                "pattern_intensity",
                minimum=5,
                maximum=100,
                step=5,
                default=DEFAULT_INTENSITY,
                unit=PERCENTAGE,
            ),
            ToySettingNumber(
                runtime,
                "pattern_tempo",
                minimum=25,
                maximum=400,
                step=5,
                default=DEFAULT_TEMPO,
                unit=PERCENTAGE,
            ),
            ToySettingNumber(
                runtime,
                "pattern_smoothness",
                minimum=0,
                maximum=100,
                step=5,
                default=DEFAULT_SMOOTHNESS,
                unit=PERCENTAGE,
            ),
            *(
                ToySettingNumber(
                    runtime,
                    f"pattern_power_{kind}",
                    minimum=0,
                    maximum=100,
                    step=5,
                    default=100,
                    unit=PERCENTAGE,
                    translation_key=POWER_KEYS[kind],
                )
                # one per output type, for toys with several (Nora, Max, ...)
                for kind in _pattern_kinds(runtime)
            ),
            ToySettingNumber(
                runtime,
                "music_delay",
                minimum=0,
                maximum=5000,
                step=50,
                default=0,
                unit=UnitOfTime.MILLISECONDS,
                category=EntityCategory.CONFIG,
            ),
        ]
    return entities


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ToyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(build_entities(entry.runtime_data))
