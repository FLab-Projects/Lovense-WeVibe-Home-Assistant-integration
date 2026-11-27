"""Media player: the pattern library with an app-like card.

Play/pause/stop, volume as overall power, next/previous within the current
category, shuffle and repeat (one = loop the pattern, all = go through the
category), a progress bar, and a media browser with the library folders.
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
from .library import CATEGORIES, CATEGORY_USER
from .runtime import ToyConfigEntry, ToyRuntime
from .toy import ToyNotConnectedError

PARALLEL_UPDATES = 0

_ROOT = "library"
_FOLDER = "category:"

_REPEAT_TO_HA = {"off": RepeatMode.OFF, "one": RepeatMode.ONE, "all": RepeatMode.ALL}
_REPEAT_FROM_HA = {value: key for key, value in _REPEAT_TO_HA.items()}


class PatternPlayerEntity(ToyEntity, MediaPlayerEntity):
    """Pattern playback exposed as a media player."""

    _attr_translation_key = "pattern_player"
    _attr_media_content_type = MediaType.MUSIC
    _attr_supported_features = (
        MediaPlayerEntityFeature.PLAY
        | MediaPlayerEntityFeature.PAUSE
        | MediaPlayerEntityFeature.STOP
        | MediaPlayerEntityFeature.PLAY_MEDIA
        | MediaPlayerEntityFeature.VOLUME_SET
        | MediaPlayerEntityFeature.PREVIOUS_TRACK
        | MediaPlayerEntityFeature.NEXT_TRACK
        | MediaPlayerEntityFeature.SHUFFLE_SET
        | MediaPlayerEntityFeature.REPEAT_SET
        | MediaPlayerEntityFeature.BROWSE_MEDIA
    )

    def __init__(self, runtime: ToyRuntime) -> None:
        super().__init__(runtime, "pattern_player")
        self._position_updated_at = dt_util.utcnow()
        self.player.on_position_reset = self._mark_position

    @callback
    def _mark_position(self) -> None:
        self._position_updated_at = dt_util.utcnow()

    @property
    def state(self) -> MediaPlayerState:
        if not self.player.playing:
            return MediaPlayerState.IDLE
        return MediaPlayerState.PAUSED if self.player.paused else MediaPlayerState.PLAYING

    @property
    def media_title(self) -> str | None:
        return self.player.title

    @property
    def media_content_id(self) -> str | None:
        return self.player.item.id if self.player.item else None

    @property
    def volume_level(self) -> float:
        return self.toy.power_scale

    @property
    def shuffle(self) -> bool:
        return self.player.shuffle

    @property
    def repeat(self) -> RepeatMode:
        return _REPEAT_TO_HA[self.player.repeat]

    @property
    def media_position(self) -> float | None:
        return self.player.position_s

    @property
    def media_position_updated_at(self) -> Any:
        return self._position_updated_at

    @property
    def media_duration(self) -> float | None:
        return self.player.duration_s

    # -- controls ---------------------------------------------------------------

    async def async_media_play(self) -> None:
        self._guard(self.player.async_play_default)

    async def async_media_pause(self) -> None:
        self.player.async_set_paused(True)

    async def async_media_stop(self) -> None:
        await self.player.async_stop()

    async def async_set_volume_level(self, volume: float) -> None:
        self.toy.async_set_power_scale(volume)

    async def async_media_next_track(self) -> None:
        self._guard(lambda: self.player.async_skip(1))

    async def async_media_previous_track(self) -> None:
        self._guard(lambda: self.player.async_skip(-1))

    async def async_set_shuffle(self, shuffle: bool) -> None:
        self.player.async_set_shuffle(shuffle)

    async def async_set_repeat(self, repeat: RepeatMode) -> None:
        self.player.async_set_repeat(_REPEAT_FROM_HA[repeat])

    async def async_play_media(self, media_type: str, media_id: str, **kwargs: Any) -> None:
        item = self.player.library.find(media_id)
        if item is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_pattern",
                translation_placeholders={"pattern": media_id},
            )
        self._guard(lambda: self.player.async_play(item))

    def _guard(self, action: Any) -> None:
        try:
            action()
        except ToyNotConnectedError as err:
            raise not_connected_error(err) from err

    # -- library ------------------------------------------------------------------

    async def async_browse_media(
        self, media_content_type: str | None = None, media_content_id: str | None = None
    ) -> BrowseMedia:
        library = self.player.library
        if media_content_id and media_content_id.startswith(_FOLDER):
            category = media_content_id.removeprefix(_FOLDER)
            return BrowseMedia(
                title=library.label("pattern_category", category, category),
                media_class=MediaClass.DIRECTORY,
                media_content_type=MediaType.MUSIC,
                media_content_id=media_content_id,
                can_play=False,
                can_expand=True,
                children_media_class=MediaClass.MUSIC,
                children=[
                    BrowseMedia(
                        title=item.name,
                        media_class=MediaClass.MUSIC,
                        media_content_type=MediaType.MUSIC,
                        media_content_id=item.id,
                        can_play=True,
                        can_expand=False,
                    )
                    for item in library.items(category)
                ],
            )
        folders = [
            BrowseMedia(
                title=library.label("pattern_category", category, category),
                media_class=MediaClass.DIRECTORY,
                media_content_type=MediaType.MUSIC,
                media_content_id=f"{_FOLDER}{category}",
                can_play=False,
                can_expand=True,
            )
            for category in CATEGORIES
            if category != CATEGORY_USER or library.items(CATEGORY_USER)
        ]
        return BrowseMedia(
            title=library.label("pattern_category", "library", "Patterns"),
            media_class=MediaClass.DIRECTORY,
            media_content_type=MediaType.MUSIC,
            media_content_id=_ROOT,
            can_play=False,
            can_expand=True,
            children=folders,
            children_media_class=MediaClass.DIRECTORY,
        )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ToyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    if entry.runtime_data.player.supported:
        async_add_entities([PatternPlayerEntity(entry.runtime_data)])
