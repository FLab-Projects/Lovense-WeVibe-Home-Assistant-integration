"""Media player: the pattern library and music, with an app-like card.

Play/pause/stop, volume as overall power, next/previous within the current
category, shuffle and repeat (one = loop the pattern, all = go through the
category), a progress bar, and a media browser with the library folders and
Home Assistant's media sources.

Music (music.py): ``play_media`` with an audio URL or a media source plays
the sound on the toy. Music Assistant's "Home Assistant media players"
provider uses exactly this, so the toy can be picked as a player in MA.
"""

from __future__ import annotations

import contextlib
from typing import Any

from homeassistant.components import media_source
from homeassistant.components.media_player import (
    BrowseError,
    BrowseMedia,
    MediaClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
    MediaType,
    RepeatMode,
    async_process_play_media_url,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .entity import ToyEntity, not_connected_error
from .library import CATEGORIES, CATEGORY_USER
from .music import MusicError
from .runtime import ToyConfigEntry, ToyRuntime, loaded_toys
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
        | MediaPlayerEntityFeature.GROUPING
        | MediaPlayerEntityFeature.CLEAR_PLAYLIST
    )

    def __init__(self, runtime: ToyRuntime) -> None:
        super().__init__(runtime, "pattern_player")
        self._position_updated_at = dt_util.utcnow()
        self.player.on_position_reset = self._mark_position

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.player.entity_id = self.entity_id

    @callback
    def _mark_position(self) -> None:
        self._position_updated_at = dt_util.utcnow()

    @property
    def state(self) -> MediaPlayerState:
        if not self.player.view.playing:
            return MediaPlayerState.IDLE
        return MediaPlayerState.PAUSED if self.player.view.paused else MediaPlayerState.PLAYING

    @property
    def media_title(self) -> str | None:
        return self.player.view.title

    @property
    def media_artist(self) -> str | None:
        return self.player.view.music_artist if self._music else None

    @property
    def media_image_url(self) -> str | None:
        return self.player.view.music_image if self._music else None

    @property
    def media_content_id(self) -> str | None:
        if self._music:
            return self.player.view.music.url if self.player.view.music else None
        if self.player.view.playing and self.player.view.follow is not None:
            return self.player.view.follow.entity_id
        return self.player.view.item.id if self.player.view.item else None

    @property
    def _music(self) -> bool:
        return self.player.view.playing and self.player.view.music is not None

    @property
    def volume_level(self) -> float:
        return self.toy.power_scale

    @property
    def shuffle(self) -> bool:
        return self.player.view.shuffle

    @property
    def repeat(self) -> RepeatMode:
        return _REPEAT_TO_HA[self.player.view.repeat]

    @property
    def media_position(self) -> float | None:
        return self.player.view.position_s

    @property
    def media_position_updated_at(self) -> Any:
        # the position is read live whenever the state is written, so it is
        # valid "now": an old timestamp next to a fresh position made the
        # studio's playhead leap ahead on every slider move
        if self.media_position is not None:
            self._position_updated_at = dt_util.utcnow()
        return self._position_updated_at

    @property
    def media_duration(self) -> float | None:
        return self.player.view.duration_s

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        ends = self.player.view.timer_ends
        view = self.player.view
        return {
            "sleep_timer_ends": ends.isoformat() if ends else None,
            # a playlist or the favourites being played (next/previous follow it)
            "queue_name": view.queue_name,
            "queue": view.queue,
        }

    # -- controls ---------------------------------------------------------------

    async def async_media_play(self) -> None:
        self._guard(self.player.view.async_play_default)

    async def async_media_pause(self) -> None:
        self.player.view.async_set_paused(True)

    async def async_media_stop(self) -> None:
        await self.player.view.async_stop()

    async def async_clear_playlist(self) -> None:
        """Stop and forget the current pattern or playlist."""
        await self.player.view.async_clear()

    async def async_set_volume_level(self, volume: float) -> None:
        self.toy.async_set_power_scale(volume)

    async def async_media_next_track(self) -> None:
        self._guard(lambda: self.player.view.async_skip(1))

    async def async_media_previous_track(self) -> None:
        self._guard(lambda: self.player.view.async_skip(-1))

    async def async_set_shuffle(self, shuffle: bool) -> None:
        self.player.view.async_set_shuffle(shuffle)

    async def async_set_repeat(self, repeat: RepeatMode) -> None:
        self.player.view.async_set_repeat(_REPEAT_FROM_HA[repeat])

    async def async_play_media(self, media_type: str, media_id: str, **kwargs: Any) -> None:
        if (item := self.player.view.library.find(media_id)) is not None:
            self._guard(lambda: self.player.view.async_play(item))
            return
        extra = kwargs.get("extra") or {}
        title = artist = image = None
        if media_source.is_media_source_id(media_id):
            play_item = await media_source.async_resolve_media(self.hass, media_id, self.entity_id)
            media_id = play_item.url
            title = getattr(play_item, "path", None)
        url = async_process_play_media_url(self.hass, media_id)
        if not url.lower().startswith(("http://", "https://")):
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_pattern",
                translation_placeholders={"pattern": media_id},
            )
        metadata = extra.get("metadata") or {}
        title = extra.get("title") or metadata.get("title") or title
        artist = metadata.get("artist") or extra.get("artist")
        image = extra.get("thumb") or metadata.get("imageUrl") or metadata.get("image_url")
        try:
            await self.player.view.async_play_music(
                url,
                title=str(title).rsplit("/", 1)[-1] if title else None,
                artist=artist,
                image=image,
            )
        except ToyNotConnectedError as err:
            raise not_connected_error(err) from err
        except MusicError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="music_failed",
                translation_placeholders={"error": str(err)},
            ) from err

    # -- groups ---------------------------------------------------------------------

    @property
    def group_members(self) -> list[str] | None:
        leader = self.player.view
        if not leader.members:
            return []
        return [p.entity_id for p in (leader, *leader.members) if p.entity_id]

    async def async_join_players(self, group_members: list[str]) -> None:
        players = {
            runtime.player.entity_id: runtime.player
            for runtime in loaded_toys(self.hass)
            if runtime.player.entity_id
        }
        unknown = [entity_id for entity_id in group_members if entity_id not in players]
        if unknown:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="not_a_toy_player",
                translation_placeholders={"entities": ", ".join(unknown)},
            )
        self.player.async_join([players[entity_id] for entity_id in group_members])

    async def async_unjoin_player(self) -> None:
        self.player.async_unjoin()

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
        if media_content_id and media_source.is_media_source_id(media_content_id):
            return await media_source.async_browse_media(
                self.hass, media_content_id, content_filter=_audio_only
            )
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
        with contextlib.suppress(BrowseError):
            # Home Assistant's media (local files, radio, ...) plays as music
            folders.append(
                await media_source.async_browse_media(self.hass, None, content_filter=_audio_only)
            )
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


def _audio_only(item: BrowseMedia) -> bool:
    return item.media_content_type.startswith("audio/")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ToyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    if entry.runtime_data.player.supported:
        async_add_entities([PatternPlayerEntity(entry.runtime_data)])
