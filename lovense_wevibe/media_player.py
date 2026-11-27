"""Media player platform: patterns as playable tracks.

The player mirrors the app-like experience: play/pause/stop, intensity as
volume, a progress bar while playing, next/previous preset and a media
browser listing saved presets and built-in modes.
"""

from __future__ import annotations

from datetime import UTC

from homeassistant.components.media_player import (
    BrowseMedia,
    MediaPlayerEntity,
    MediaPlayerEntityDescription,
    MediaPlayerEntityFeature,
    MediaPlayerState,
    MediaType,
    RepeatMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DATA_KEY
from .coordinator import ButtplugCoordinator
from .device import ButtplugDevice
from .entity import ButtplugEntity
from .patterns import MODES

#: browsable built-in modes (off = stop, custom = driven by the sequence
#: entity / presets, so neither is a standalone library item)
_BROWSABLE_MODES = [mode for mode in MODES if mode not in ("off", "custom")]

_MODE_TITLES = {mode: mode.replace("_", " ").title() for mode in MODES}


class ButtplugPatternPlayer(ButtplugEntity, MediaPlayerEntity):
    """Pattern playback exposed as a media player."""

    _attr_supported_features = (
        MediaPlayerEntityFeature.PLAY
        | MediaPlayerEntityFeature.PAUSE
        | MediaPlayerEntityFeature.STOP
        | MediaPlayerEntityFeature.PLAY_MEDIA
        | MediaPlayerEntityFeature.TURN_OFF
        | MediaPlayerEntityFeature.VOLUME_SET
        | MediaPlayerEntityFeature.PREVIOUS_TRACK
        | MediaPlayerEntityFeature.NEXT_TRACK
        | MediaPlayerEntityFeature.BROWSE_MEDIA
    )

    def __init__(
        self,
        coordinator: ButtplugCoordinator,
        device: ButtplugDevice,
        entity_description: MediaPlayerEntityDescription,
    ) -> None:
        super().__init__(coordinator, device)
        self.entity_description = entity_description
        self._attr_unique_id = f"{device.address}_pattern_player"
        self._attr_repeat = RepeatMode.ALL
        self._attr_volume_level = float(device.power_scale)
        self._unregisters: list = []
        self._refresh_state()

    # -- wiring -------------------------------------------------------------

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._unregisters = [
            self.device.add_pattern_mode_listener(self._on_mode_changed),
            self.device.add_power_scale_listener(self._on_power_scale_changed),
        ]

    async def async_will_remove_from_hass(self) -> None:
        for remove in self._unregisters:
            remove()
        self._unregisters = []
        await super().async_will_remove_from_hass()

    def _on_mode_changed(self, mode: str) -> None:
        self._refresh_state()
        self._touch_position()
        self.async_write_ha_state()

    def _on_power_scale_changed(self) -> None:
        self._attr_volume_level = float(self.device.power_scale)
        self.async_write_ha_state()

    def _touch_position(self) -> None:
        from datetime import datetime

        self._attr_media_position_updated_at = datetime.now(UTC)

    @property
    def media_position_updated_at(self) -> float | None:
        """When media_position was last updated (drives the progress bar)."""
        return getattr(self, "_attr_media_position_updated_at", None)

    def _refresh_state(self) -> None:
        mode = self.device.pattern_mode
        if mode == "off":
            self._attr_state = MediaPlayerState.OFF
            self._attr_media_title = None
        else:
            self._attr_state = (
                MediaPlayerState.PAUSED
                if self.device.pattern_paused
                else MediaPlayerState.PLAYING
            )
            if mode == "custom" and self.device.current_preset_name:
                self._attr_media_title = self.device.current_preset_name
            else:
                self._attr_media_title = _MODE_TITLES.get(mode, mode)

    @property
    def media_position(self) -> float | None:
        return self.device.pattern_position_s

    @property
    def media_duration(self) -> float | None:
        return self.device.pattern_duration_s

    # -- controls -----------------------------------------------------------

    async def async_media_play(self) -> None:
        mode = self.device.pattern_mode
        if mode == "off":
            # resume with the custom sequence when there is one, else wave
            target = "custom" if self.device.custom_pattern_levels else "wave"
            self.device.play_mode(target)
            return
        self.device.set_pattern_paused(False)
        self._refresh_state()
        self._touch_position()
        self.async_write_ha_state()

    async def async_media_pause(self) -> None:
        self.device.set_pattern_paused(True)
        self._refresh_state()
        self.async_write_ha_state()

    async def async_media_stop(self) -> None:
        await self.device.async_stop_all()

    async def async_turn_off(self) -> None:
        """Power the toy off completely (media card power button)."""
        await self.device.async_power_off()

    async def async_set_volume_level(self, volume: float) -> None:
        """Volume = overall power for vibration, air and rotation."""
        self.device.set_power_scale(float(volume))
        self._attr_volume_level = float(volume)
        self.async_write_ha_state()

    async def async_media_next_track(self) -> None:
        await self._skip_track(self.device.next_preset)

    async def async_media_previous_track(self) -> None:
        await self._skip_track(self.device.previous_preset)

    async def _skip_track(self, skipper) -> None:
        name = skipper()
        if name is None:
            return
        preset_names = {item["name"] for item in self.device.presets}
        if name in preset_names:
            self.device.set_pattern_mode("custom")
        elif name in _BROWSABLE_MODES:
            self.device.set_pattern_mode(name)
        self._refresh_state()
        self.async_write_ha_state()

    async def async_play_media(
        self, media_type: str, media_id: str, **kwargs
    ) -> None:
        if media_type == MediaType.URL:
            from .text import parse_pattern_sequence

            self.device.set_custom_pattern(parse_pattern_sequence(media_id))
            self.device.set_pattern_mode("custom")
            return
        if media_id in [item["name"] for item in self.device.presets]:
            self.device.play_preset(media_id)
            self._refresh_state()
            self.async_write_ha_state()
            return
        if media_id in _BROWSABLE_MODES:
            self.device.play_mode(media_id)
            self._refresh_state()
            self.async_write_ha_state()

    async def async_browse_media(
        self, media_content_type: str | None = None, media_content_id: str | None = None
    ) -> BrowseMedia:
        """Library: saved presets + built-in modes."""
        children = [
            BrowseMedia(
                title=f"Preset: {item['name']}",
                media_class="music",
                media_content_type=MediaType.MUSIC,
                media_content_id=item["name"],
                can_play=True,
                can_expand=False,
            )
            for item in self.device.presets
        ]
        children.extend(
            BrowseMedia(
                title=_MODE_TITLES[mode],
                media_class="music",
                media_content_type=MediaType.MUSIC,
                media_content_id=mode,
                can_play=True,
                can_expand=False,
            )
            for mode in _BROWSABLE_MODES
        )
        return BrowseMedia(
            title="Patterns",
            media_class="directory",
            media_content_type=MediaType.MUSIC,
            media_content_id="patterns",
            can_play=False,
            can_expand=True,
            children=children,
        )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the pattern player for devices with vibration."""
    data: dict = hass.data[DATA_KEY][entry.entry_id]
    device: ButtplugDevice = data["device"]
    coordinator: ButtplugCoordinator = data["coordinator"]

    if not device.supports_generated_patterns():
        return
    async_add_entities(
        [
            ButtplugPatternPlayer(
                coordinator,
                device,
                MediaPlayerEntityDescription(
                    key="pattern_player",
                    translation_key="pattern_player",
                    icon="mdi:play-box-multiple",
                ),
            )
        ]
    )
