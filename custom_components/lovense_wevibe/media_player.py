"""Media player: pattern playback with an app-like card.

Play/pause/stop, volume as overall power, next/previous preset, a progress
bar for sequence modes and a media browser with presets and built-in modes.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.media_player import (
    BrowseMedia,
    MediaClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
    MediaType,
    RepeatMode,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .entity import ToyEntity, not_connected_error
from .pattern_player import BUILTIN_MODES
from .runtime import ToyConfigEntry, ToyRuntime
from .text import parse_sequence
from .toy import ToyNotConnectedError

PARALLEL_UPDATES = 0

_MEDIA_PRESET = "preset:"
_MEDIA_MODE = "mode:"
_BROWSABLE_MODES = (*BUILTIN_MODES, "random_preset")
_MODE_TITLES = {mode: mode.replace("_", " ").title() for mode in (*_BROWSABLE_MODES, "custom")}


class PatternPlayerEntity(ToyEntity, MediaPlayerEntity):
    """Pattern playback exposed as a media player."""

    _attr_translation_key = "pattern_player"
    _attr_media_content_type = MediaType.MUSIC
    _attr_repeat = RepeatMode.ALL
    _attr_supported_features = (
        MediaPlayerEntityFeature.PLAY
        | MediaPlayerEntityFeature.PAUSE
        | MediaPlayerEntityFeature.STOP
        | MediaPlayerEntityFeature.PLAY_MEDIA
        | MediaPlayerEntityFeature.VOLUME_SET
        | MediaPlayerEntityFeature.PREVIOUS_TRACK
        | MediaPlayerEntityFeature.NEXT_TRACK
        | MediaPlayerEntityFeature.BROWSE_MEDIA
    )

    def __init__(self, runtime: ToyRuntime) -> None:
        super().__init__(runtime, "pattern_player")
        self._last_mode = "off"
        self._position_updated_at = dt_util.utcnow()

    @property
    def state(self) -> MediaPlayerState:
        if not self.player.playing:
            return MediaPlayerState.IDLE
        return MediaPlayerState.PAUSED if self.player.paused else MediaPlayerState.PLAYING

    @property
    def media_title(self) -> str | None:
        mode = self.player.mode
        if mode == "off":
            return None
        if mode == "custom" and self.player.current_preset:
            return self.player.current_preset
        return _MODE_TITLES.get(mode, mode)

    @property
    def volume_level(self) -> float:
        return self.toy.power_scale

    @property
    def media_position(self) -> float | None:
        return self.player.position_s

    @property
    def media_position_updated_at(self) -> Any:
        return self._position_updated_at

    @property
    def media_duration(self) -> float | None:
        return self.player.duration_s

    @callback
    def _async_toy_updated(self) -> None:
        if self.player.mode != self._last_mode:
            self._last_mode = self.player.mode
            self._position_updated_at = dt_util.utcnow()
        super()._async_toy_updated()

    # -- controls ---------------------------------------------------------------

    async def async_media_play(self) -> None:
        try:
            if self.player.playing:
                self.player.async_set_paused(False)
            else:
                self.player.async_set_mode("custom" if self.player.custom_levels else "wave")
        except ToyNotConnectedError as err:
            raise not_connected_error(err) from err

    async def async_media_pause(self) -> None:
        self.player.async_set_paused(True)

    async def async_media_stop(self) -> None:
        await self.player.async_stop()

    async def async_set_volume_level(self, volume: float) -> None:
        self.toy.async_set_power_scale(volume)

    async def async_media_next_track(self) -> None:
        self._skip(1)

    async def async_media_previous_track(self) -> None:
        self._skip(-1)

    def _skip(self, direction: int) -> None:
        try:
            self.player.async_skip(direction)
        except ToyNotConnectedError as err:
            raise not_connected_error(err) from err

    async def async_play_media(self, media_type: str, media_id: str, **kwargs: Any) -> None:
        try:
            if media_id.startswith(_MEDIA_PRESET):
                if not self.player.async_play_preset(media_id.removeprefix(_MEDIA_PRESET)):
                    raise _unknown_media(media_id)
            elif media_id.startswith(_MEDIA_MODE):
                mode = media_id.removeprefix(_MEDIA_MODE)
                if mode not in _BROWSABLE_MODES:
                    raise _unknown_media(media_id)
                self.player.async_set_mode(mode)
            else:
                # a raw sequence such as "5,10,0"
                try:
                    levels = parse_sequence(media_id)
                except ValueError as err:
                    raise _unknown_media(media_id) from err
                self.player.async_set_custom_levels(levels)
                self.player.current_preset = None
                self.player.async_set_mode("custom")
        except ToyNotConnectedError as err:
            raise not_connected_error(err) from err

    async def async_browse_media(
        self, media_content_type: str | None = None, media_content_id: str | None = None
    ) -> BrowseMedia:
        children = [
            _media_item(name, f"{_MEDIA_PRESET}{name}") for name in self.player.preset_names()
        ]
        children += [
            _media_item(_MODE_TITLES[mode], f"{_MEDIA_MODE}{mode}") for mode in _BROWSABLE_MODES
        ]
        return BrowseMedia(
            title="Patterns",
            media_class=MediaClass.DIRECTORY,
            media_content_type=MediaType.MUSIC,
            media_content_id="patterns",
            can_play=False,
            can_expand=True,
            children=children,
            children_media_class=MediaClass.MUSIC,
        )


def _media_item(title: str, media_id: str) -> BrowseMedia:
    return BrowseMedia(
        title=title,
        media_class=MediaClass.MUSIC,
        media_content_type=MediaType.MUSIC,
        media_content_id=media_id,
        can_play=True,
        can_expand=False,
    )


def _unknown_media(media_id: str) -> ServiceValidationError:
    return ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key="unknown_media",
        translation_placeholders={"media_id": media_id},
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ToyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    if entry.runtime_data.player.supported:
        async_add_entities([PatternPlayerEntity(entry.runtime_data)])
