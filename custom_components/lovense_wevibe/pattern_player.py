"""Pattern playback for one toy (format v2).

Every pattern — generated, from the pack, imported or typed — plays through
the same loop: every TICK the current position is sampled per output track,
shaped by the user's modifiers and sent through ``Toy.async_apply_output``
(which caps, scales and coalesces). Modifiers:

- intensity: gain in percent (the toy's max level still applies on top);
- tempo: playback speed in percent;
- smoothness: low-pass filter on the output values.

Besides patterns the player drives a toy from music (music.py), from another
entity's value ("follow", e.g. a heart-rate sensor) and live from the
studio. Toys can be grouped like media players (``media_player.join``): the
leader's engine drives every member, each through its own channel plan,
range and intensity.

Playback stops when the link drops and never resumes by itself.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
import random
from typing import Any, Literal

from homeassistant.components.ffmpeg import get_ffmpeg_manager
from homeassistant.core import (
    CALLBACK_TYPE,
    Event,
    EventStateChangedData,
    HomeAssistant,
    State,
    callback,
)
from homeassistant.helpers.event import async_call_later, async_track_state_change_event
from homeassistant.util import dt as dt_util

from . import pattern_codec
from .channels import ChannelPlan, channel_value, plan_channels
from .const import DOMAIN
from .library import CATEGORY_GENERATED, CATEGORY_USER, LibraryItem, PatternLibrary
from .music import MusicSession
from .pattern_model import Pattern, from_levels
from .toy import Toy

_LOGGER = logging.getLogger(__name__)

TICK = 0.1
#: a library pattern that begins in near silence starts at its first felt moment
AUDIBLE = 0.05
SILENT_INTRO_MAX_MS = 60_000
#: the sleep timer fades out over this many seconds before stopping
FADE_OUT_S = 8.0
#: a fade-in starts at this intensity (%)
FADE_IN_START = 5.0
#: outputs a pattern can drive
PATTERN_OUTPUT_TYPES = ("vibrate", "rotate", "constrict", "oscillate")
#: step of the typed sequence ("5,10,0") at 100 % tempo
SEQUENCE_STEP_MS = 500

#: live control switches the outputs off after this many quiet seconds
LIVE_WATCHDOG = 2.0

DEFAULT_INTENSITY = 100.0
DEFAULT_TEMPO = 100.0
DEFAULT_SMOOTHNESS = 0.0

Repeat = Literal["off", "one", "all"]


@dataclass(slots=True)
class FollowTarget:
    """An entity whose value drives the toy (see async_follow)."""

    entity_id: str
    attribute: str | None
    low: float
    high: float
    track: str
    title: str
    unsub: CALLBACK_TYPE

    def value(self, state: State | None) -> float:
        """0..1 from the state (0 when unknown, unavailable or not a number)."""
        if state is None:
            return 0.0
        raw = state.attributes.get(self.attribute) if self.attribute else state.state
        try:
            number = float(raw)  # type: ignore[arg-type]
        except TypeError, ValueError:
            return 0.0
        return max(0.0, min(1.0, (number - self.low) / (self.high - self.low)))


class PatternPlayer:
    """Plays library patterns and ad-hoc patterns on one toy."""

    def __init__(self, hass: HomeAssistant, toy: Toy, library: PatternLibrary) -> None:
        self.hass = hass
        self.toy = toy
        self.library = library
        self.intensity = DEFAULT_INTENSITY
        self.tempo = DEFAULT_TEMPO
        self.smoothness = DEFAULT_SMOOTHNESS
        self.custom_levels: list[int] = []
        self.shuffle = False
        self.repeat: Repeat = "one"

        #: what is playing (an ad-hoc pattern has no library item)
        self.pattern: Pattern | None = None
        self.item: LibraryItem | None = None
        #: a playlist or favourites being played: next/previous go through
        #: these ids instead of the item's category
        self.queue: list[str] | None = None
        self.queue_name: str | None = None
        self.playing = False
        self.paused = False
        self.position_ms = 0.0
        self._outputs_enabled: dict[str, bool] = {}
        #: per output type: share of the pattern it gets (0..1), on top of intensity
        self.output_gain: dict[str, float] = {}
        self._smoothed: dict[tuple[str, int], float] = {}
        self._task: asyncio.Task[None] | None = None
        self._timer_unsub: CALLBACK_TYPE | None = None
        #: when the automatic stop (sleep timer, ``minutes``) fires, or None
        self.timer_ends: datetime | None = None
        #: 1.0 while playing; falls to 0 during the sleep timer's fade-out
        self.fade = 1.0
        self._fade_task: asyncio.Task[None] | None = None
        #: a gentle start (play_pattern fade_in): raises the intensity step by step
        self._ramp_task: asyncio.Task[None] | None = None
        self._live_unsub: CALLBACK_TYPE | None = None
        self._plan_key: tuple[Any, ...] | None = None
        self._plan: ChannelPlan | None = None
        #: fit tracks to the toy's outputs (channels.py); off: direct matches only
        self.adapt = True
        #: counts play requests, so a slow pack build cannot override a newer one
        self._play_request = 0
        #: music mode (music.py): the stream being analysed and what it is
        self.music: MusicSession | None = None
        self.music_title: str | None = None
        self.music_artist: str | None = None
        self.music_image: str | None = None
        #: how long the toy waits for the speakers
        self.music_delay_ms = 0.0
        #: follow mode: the entity driving the toy
        self.follow: FollowTarget | None = None
        #: groups (media_player.join): the leader drives its members
        self.leader: PatternPlayer | None = None
        self.members: list[PatternPlayer] = []
        #: the media player entity, for group membership by entity id
        self.entity_id: str | None = None
        self._once = False
        self._unsubs: list[CALLBACK_TYPE] = []
        #: called when playback state changes (media player position anchor)
        self.on_position_reset: Callable[[], None] | None = None

    @callback
    def async_start(self) -> None:
        self._unsubs = [
            self.toy.async_add_link_lost_listener(self._async_on_link_lost),
            self.library.async_add_listener(self._async_on_library_changed),
        ]

    @callback
    def async_shutdown(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs = []
        self.async_unjoin()
        self._cancel_task()
        self._cancel_timer()
        self._cancel_ramp()
        self._cancel_live()

    # -- capabilities -------------------------------------------------------------

    @property
    def supported(self) -> bool:
        return bool(self.pattern_outputs())

    def pattern_outputs(self) -> list[tuple[str, int, int, int]]:
        """(type, index, low, high) of the outputs a pattern can drive."""
        result = []
        for output in self.toy.level_outputs:
            if output["type"] in PATTERN_OUTPUT_TYPES:
                index = int(output["index"])
                low, high = self.toy.user_range(output["type"], index)
                result.append((output["type"], index, low, high))
        return result

    def output_enabled(self, output_type: str) -> bool:
        return self._outputs_enabled.get(output_type, True)

    # -- state ---------------------------------------------------------------------

    @property
    def title(self) -> str | None:
        if self.playing and self.music is not None:
            return self.music_title
        if self.playing and self.follow is not None:
            return self.follow.title
        if not self.playing or self.pattern is None:
            return None
        return self.item.name if self.item else self.pattern.name

    @property
    def duration_s(self) -> float | None:
        if self.pattern is None or not self.playing:
            return None
        return round(self.pattern.duration_ms / 1000 * 100 / self.tempo, 1)

    @property
    def position_s(self) -> float | None:
        if self.playing and self.music is not None:
            return round(self.music.position_s, 1)
        if self.pattern is None or not self.playing:
            return None
        return round(self.position_ms / 1000 * 100 / self.tempo, 1)

    @property
    def view(self) -> PatternPlayer:
        """Whose playback this toy shows: its group leader's, or its own."""
        return self.leader or self

    @callback
    def _changed(self) -> None:
        self.toy.async_notify()
        for member in self.members:  # members show the leader's state
            member.toy.async_notify()

    # -- control ----------------------------------------------------------------------

    @callback
    def async_play(
        self,
        target: LibraryItem | Pattern,
        *,
        minutes: float | None = None,
        once: bool = False,
        start_ms: float = 0.0,
        pattern: Pattern | None = None,
    ) -> None:
        """Start a library item or an ad-hoc pattern from the beginning.

        ``minutes`` arms an automatic stop (a running timer is kept otherwise);
        ``once`` plays a single cycle whatever the repeat mode. ``pattern``
        plays instead of the item's own (a pack session's head, see below).
        A library item that opens in near silence starts at its first felt
        moment, so pressing play is answered at once.
        """
        self.toy.require_link()
        self._play_request += 1
        if pattern is None and isinstance(target, LibraryItem) and not target.ready:
            # a pack session is built in a worker thread first (a fraction of a
            # second); the newest request wins if several arrive meanwhile
            request = self._play_request
            self.hass.async_create_task(
                self._async_play_prepared(target, request, minutes, start_ms, once),
                f"{DOMAIN} prepare {target.id}",
            )
            return
        self._leave_group()
        if self.music is not None:
            self.music.stop()
            self.music = None
        self._stop_follow()
        if self.queue is not None and (
            not isinstance(target, LibraryItem) or target.id not in self.queue
        ):
            self.queue = self.queue_name = None  # something outside the playlist
        if isinstance(target, LibraryItem):
            self.item, pattern = target, pattern or target.pattern
        else:
            self.item, pattern = None, target
        if pattern.generator:
            pattern = pattern_codec.generate(pattern.generator, seed=random.getrandbits(32))
        self.pattern = pattern
        if not start_ms and self.item is not None:
            start_ms = self._first_felt_ms(pattern)
        self.position_ms = max(0.0, float(start_ms)) % pattern.duration_ms
        self.playing = True
        self.paused = False
        self._once = once
        self._smoothed.clear()
        if minutes:
            self._arm_timer(minutes)
        if self._task is None or self._task.done():
            # not eager: a very short pattern may switch patterns on its first
            # tick, which must not re-enter here before _task is assigned
            self._task = self.hass.async_create_background_task(
                self._async_loop(), f"{DOMAIN} pattern {self.toy.address}", eager_start=False
            )
        self._reset_position()
        self._changed()

    async def _async_play_prepared(
        self,
        item: LibraryItem,
        request: int,
        minutes: float | None,
        start_ms: float,
        once: bool,
    ) -> None:
        head = None
        if item.head is not None:
            # a session's first minute takes milliseconds: play it right away,
            # compose the whole session meanwhile and carry on seamlessly
            head = await self.hass.async_add_executor_job(item.head)
            if request != self._play_request or not self.toy.connected:
                return  # something else was asked for in the meantime
            self.async_play(item, minutes=minutes, start_ms=start_ms, once=once, pattern=head)
            request = self._play_request
        await self.library.async_prepare(item)
        if request != self._play_request or not self.toy.connected:
            return
        if head is None:
            self.async_play(item, minutes=minutes, start_ms=start_ms, once=once)
        elif self.item is item and self.pattern is head:
            self.pattern = item.pattern  # same timeline: the position stays

    def _first_felt_ms(self, pattern: Pattern) -> float:
        """Where the pattern first moves this toy noticeably (0 if it starts so)."""
        channels = [
            c for c in self.channel_plan(pattern.tracks).channels if self.output_enabled(c.kind)
        ]
        if not channels:
            return 0.0
        for time_ms in range(0, min(SILENT_INTRO_MAX_MS, pattern.duration_ms), 100):
            if any(abs(channel_value(c, pattern.value_at, time_ms)) >= AUDIBLE for c in channels):
                return float(max(0, time_ms - 200))
        return 0.0

    async def async_play_music(
        self,
        url: str,
        *,
        title: str | None = None,
        artist: str | None = None,
        image: str | None = None,
    ) -> None:
        """Play an audio stream on the toy (music.py); raises MusicError."""
        self.toy.require_link()
        self._leave_group()
        session = MusicSession(
            get_ffmpeg_manager(self.hass).binary,
            url,
            on_values=self._on_music_values,
            on_end=self._on_music_end,
            delay_s=lambda: self.music_delay_ms / 1000,
        )
        self._cancel_live()
        self._cancel_task()
        try:
            await session.async_start()
        except Exception:
            if self.playing:
                self.playing = False
                self.paused = False
                self._zero_outputs()
                self._changed()
            raise
        self.music = session
        self.music_title, self.music_artist, self.music_image = title, artist, image
        self.pattern = None
        self.item = None
        self.playing = True
        self.paused = False
        self._smoothed.clear()
        self._reset_position()
        self._changed()

    @callback
    def _on_music_values(self, values: dict[str, float]) -> None:
        if self.playing and not self.paused:
            self._apply_values(values, intensity=True, smooth=True)

    @callback
    def _on_music_end(self, error: str | None) -> None:
        self.music = None
        if self.playing and self.pattern is None:
            self.playing = False
            self.paused = False
            self._zero_outputs()
            self._changed()

    # -- follow an entity -----------------------------------------------------------------

    @callback
    def async_follow(
        self,
        entity_id: str,
        *,
        attribute: str | None = None,
        low: float | None = None,
        high: float | None = None,
        track: str = "vibrate",
        minutes: float | None = None,
    ) -> None:
        """Let another entity's value drive the toy, live.

        The value is mapped from ``low``..``high`` (default: the entity's own
        min/max, e.g. an input_number, else 0..100) to 0..1 on ``track``,
        then through the channel plan, intensity and maximum level. Unknown
        or non-numeric states count as 0. Raises ValueError for a missing
        entity or an empty range.
        """
        self.toy.require_link()
        state = self.hass.states.get(entity_id)
        if state is None:
            raise ValueError(f"unknown entity {entity_id}")
        low = float(state.attributes.get("min", 0) if low is None else low)
        high = float(state.attributes.get("max", 100) if high is None else high)
        if high == low:
            raise ValueError("min and max must differ")
        self._leave_group()
        self._cancel_live()
        self._cancel_task()
        self.follow = FollowTarget(
            entity_id=entity_id,
            attribute=attribute,
            low=low,
            high=high,
            track=track,
            title=str(state.attributes.get("friendly_name") or entity_id),
            unsub=async_track_state_change_event(self.hass, [entity_id], self._on_follow_event),
        )
        self.pattern = None
        self.item = None
        self.playing = True
        self.paused = False
        self._smoothed.clear()
        if minutes:
            self._arm_timer(minutes)
        self._apply_follow(state)
        self._reset_position()
        self._changed()

    @callback
    def _on_follow_event(self, event: Event[EventStateChangedData]) -> None:
        self._apply_follow(event.data["new_state"])

    @callback
    def _apply_follow(self, state: State | None) -> None:
        follow = self.follow
        if follow is None or not self.playing or self.paused:
            return
        self._apply_values({follow.track: follow.value(state)}, intensity=True)

    @callback
    def _stop_follow(self) -> None:
        if self.follow is not None:
            self.follow.unsub()
            self.follow = None

    # -- groups -------------------------------------------------------------------------------

    @callback
    def async_join(self, others: list[PatternPlayer]) -> None:
        """Make the other toys follow this one (media_player.join)."""
        self._leave_group()
        for other in others:
            if other is self or other in self.members:
                continue
            other.async_unjoin()
            other._cancel_live()
            other._cancel_task()
            other._cancel_timer()
            other.playing = False
            other.paused = False
            other._zero_local()
            other.leader = self
            self.members.append(other)
            other._changed()
        if self.playing and self.music is None and self.pattern is not None:
            self._reset_position()
        self._changed()

    @callback
    def async_unjoin(self) -> None:
        """Leave the group; a leader releases all its members."""
        self._leave_group()
        members, self.members = self.members, []
        for member in members:
            member.leader = None
            member._zero_local()
            member._changed()
        if members:
            self._changed()

    @callback
    def _leave_group(self) -> None:
        leader = self.leader
        if leader is None:
            return
        self.leader = None
        if self in leader.members:
            leader.members.remove(self)
        self._zero_local()
        leader._changed()
        self._changed()

    @callback
    def async_set_music_delay(self, delay_ms: float) -> None:
        self.music_delay_ms = max(0.0, min(5000.0, float(delay_ms)))
        self._changed()

    @callback
    def async_play_sequence(self, levels: list[int], *, loop: bool = True) -> None:
        pattern = from_levels(levels, SEQUENCE_STEP_MS, name="Sequence")
        pattern.loop = loop
        self.async_play(pattern)

    @callback
    def async_play_default(self) -> None:
        """Play/resume button with nothing selected."""
        if self.playing and (
            self.pattern is not None or self.music is not None or self.follow is not None
        ):
            self.async_set_paused(False)
        elif self.item is not None:
            self.async_play(self.item)
        elif self.custom_levels:
            self.async_play_sequence(self.custom_levels)
        else:
            self.async_play(self.library.items(CATEGORY_GENERATED)[0])

    @callback
    def async_stop_patterns(self) -> None:
        """Stop playback and switch off what the pattern drove.

        A running timer stays armed: it stops whatever plays when it fires.
        """
        self._cancel_ramp()
        if not self.playing:
            return
        self._cancel_task()
        self.playing = False
        self.paused = False
        self._zero_outputs()
        self._changed()

    async def async_stop(self) -> None:
        """Stop playback, timers and every output."""
        self._cancel_timer()
        self._cancel_ramp()
        self._cancel_live()
        self._cancel_task()
        self.playing = False
        self.paused = False
        for member in self.members:
            member._zero_local()
        self._changed()
        await self.toy.async_stop_all()

    @callback
    def async_set_paused(self, paused: bool) -> None:
        if not self.playing:
            return
        self.paused = bool(paused)
        if self.music is not None:
            if self.paused:
                self.music.pause()
            else:
                self.music.resume()
        if self.paused:
            self._zero_outputs()
        elif self.follow is not None:
            self._apply_follow(self.hass.states.get(self.follow.entity_id))
        self._reset_position()
        self._changed()

    @callback
    def async_skip(self, direction: int) -> None:
        """Next/previous pattern of the current category."""
        queue = self._queue()
        if not queue:
            return
        if self.shuffle and len(queue) > 1:
            choices = [item for item in queue if item is not self.item]
            self.async_play(random.choice(choices))
            return
        try:
            index = queue.index(self.item)  # type: ignore[arg-type]
        except ValueError:
            index = -1 if direction > 0 else 0
        self.async_play(queue[(index + direction) % len(queue)])

    @callback
    def async_play_queue(
        self, ids: list[str], start_id: str | None = None, name: str | None = None
    ) -> None:
        """Play a list of library items (a playlist, the favourites) in turn."""
        items = [item for i in ids if (item := self.library.get(i)) is not None]
        if not items:
            return
        self.queue = [item.id for item in items]
        self.queue_name = name
        start = self.library.get(start_id) if start_id else None
        if start is None or start.id not in self.queue:
            start = random.choice(items) if self.shuffle else items[0]
        self.async_play(start)

    async def async_clear(self) -> None:
        """Stop and forget what was playing: the player starts empty."""
        await self.async_stop()
        self.item = None
        self.pattern = None
        self.queue = self.queue_name = None
        self._changed()

    def _queue(self) -> list[LibraryItem]:
        if self.queue:
            items = [item for i in self.queue if (item := self.library.get(i)) is not None]
            if items:
                return items
        category = self.item.category if self.item else CATEGORY_USER
        return self.library.items(category) or self.library.items(CATEGORY_GENERATED)

    # -- live control (recording in the studio) ---------------------------------------

    @callback
    def async_live(self, values: dict[str, float]) -> None:
        """Drive the outputs directly with normalized values (0..1, rotation -1..1).

        Used while recording: every call re-arms a watchdog that switches the
        outputs off when the client goes quiet (closed tab, lost network).
        """
        self.toy.require_link()
        self._leave_group()
        if self.playing:
            self._cancel_task()
            self.playing = False
            self.paused = False
            self._changed()
        self._apply_values(values)
        self._cancel_live()
        self._live_unsub = async_call_later(self.hass, LIVE_WATCHDOG, self._async_live_timeout)

    @callback
    def _async_live_timeout(self, _now: Any) -> None:
        self._live_unsub = None
        _LOGGER.debug("%s: live control went quiet, stopping", self.toy.address)
        self._zero_outputs()

    @callback
    def _cancel_live(self) -> None:
        if self._live_unsub is not None:
            self._live_unsub()
            self._live_unsub = None

    # -- settings -----------------------------------------------------------------------

    @callback
    def async_set_intensity(self, value: float) -> None:
        self._cancel_ramp()  # a hand on the slider wins over a fade-in
        self.intensity = max(0.0, min(100.0, float(value)))
        self._changed()

    @callback
    def async_fade_in(self, target: float, seconds: float) -> None:
        """Raise the intensity from a whisper to ``target`` over ``seconds``."""
        self._cancel_ramp()
        target = max(0.0, min(100.0, float(target)))
        start = min(FADE_IN_START, target)
        self.intensity = start
        self._changed()
        self._ramp_task = self.hass.async_create_background_task(
            self._async_ramp(start, target, seconds), f"{DOMAIN} fade-in"
        )

    async def _async_ramp(self, start: float, target: float, seconds: float) -> None:
        steps = max(1, round(seconds))
        for step in range(1, steps + 1):
            await asyncio.sleep(seconds / steps)
            self.intensity = start + (target - start) * step / steps
            # the entity follows in whole percents, not every second
            if step % 5 == 0 or step == steps:
                self._changed()
        self._ramp_task = None

    @callback
    def _cancel_ramp(self) -> None:
        if self._ramp_task is not None:
            self._ramp_task.cancel()
            self._ramp_task = None

    @callback
    def async_set_tempo(self, value: float) -> None:
        self.tempo = max(10.0, min(400.0, float(value)))
        self._reset_position()
        self._changed()

    @callback
    def async_set_smoothness(self, value: float) -> None:
        self.smoothness = max(0.0, min(100.0, float(value)))
        self._changed()

    @callback
    def async_set_shuffle(self, shuffle: bool) -> None:
        self.shuffle = bool(shuffle)
        self._changed()

    @callback
    def async_set_repeat(self, repeat: Repeat) -> None:
        self.repeat = repeat
        self._changed()

    @callback
    def async_set_output_gain(self, output_type: str, percent: float) -> None:
        """How much of the pattern one output type gets (0-100 %)."""
        self.output_gain[output_type] = max(0.0, min(1.0, float(percent) / 100))
        self._changed()

    @callback
    def async_set_output_enabled(self, output_type: str, enabled: bool) -> None:
        self._outputs_enabled[output_type] = bool(enabled)
        if not enabled and self.playing:
            for kind, index, _low, _high in self.pattern_outputs():
                if kind == output_type:
                    self.toy.async_apply_output(kind, index, 0)
        self._changed()

    @callback
    def async_set_adapt(self, adapt: bool) -> None:
        self.adapt = bool(adapt)
        if self.playing and self.pattern is not None:
            # outputs that lose their track must not keep the last level
            driven = {(c.kind, c.index) for c in self.channel_plan(self.pattern.tracks).channels}
            for kind, index, _low, _high in self.pattern_outputs():
                if (kind, index) not in driven:
                    self.toy.async_apply_output(kind, index, 0)
                    self._smoothed.pop((kind, index), None)
        self._changed()

    @callback
    def async_set_custom_levels(self, levels: list[int]) -> None:
        self.custom_levels = [int(level) for level in levels]
        self._changed()

    # -- timers -------------------------------------------------------------------------

    async def async_vibrate_for(self, level: float, minutes: float) -> None:
        """Static vibration that stops automatically after N minutes."""
        self._leave_group()
        self.async_stop_patterns()
        vibrator = next(
            (int(o["index"]) for o in self.toy.level_outputs if o["type"] == "vibrate"), None
        )
        if vibrator is None:
            return
        self.toy.async_set_level("vibrate", vibrator, level)
        self._arm_timer(minutes)

    @callback
    def async_set_sleep_timer(self, minutes: float) -> None:
        """Stop everything in N minutes, fading out gently; 0 cancels the timer."""
        if minutes > 0:
            self._arm_timer(minutes)
        else:
            self._cancel_timer()
        self._changed()

    @property
    def _fade_factor(self) -> float:
        """The fade-out of this player, or of the leader driving it."""
        return self.fade * (self.leader.fade if self.leader is not None else 1.0)

    @callback
    def _arm_timer(self, minutes: float) -> None:
        self._cancel_timer()
        self.timer_ends = dt_util.utcnow() + timedelta(minutes=minutes)
        self._timer_unsub = async_call_later(self.hass, minutes * 60.0, self._async_time_up)

    @callback
    def _async_time_up(self, _now: Any) -> None:
        self._timer_unsub = None
        self.timer_ends = None
        self._fade_task = self.hass.async_create_background_task(
            self._async_fade_out(), f"{DOMAIN} timer fade-out"
        )

    async def _async_fade_out(self) -> None:
        """Patterns, music and follow mode fade out over a few seconds, then stop."""
        if self.playing and not self.paused:
            steps = max(1, round(FADE_OUT_S / TICK))
            for step in range(1, steps + 1):
                self.fade = 1.0 - step / steps
                await asyncio.sleep(TICK)
        self._fade_task = None
        await self.async_stop()

    @callback
    def _cancel_timer(self) -> None:
        if self._timer_unsub is not None:
            self._timer_unsub()
            self._timer_unsub = None
        if self._fade_task is not None and asyncio.current_task() is not self._fade_task:
            self._fade_task.cancel()
            self._fade_task = None
        self.timer_ends = None
        self.fade = 1.0

    @callback
    def _cancel_task(self) -> None:
        """Stop the playback engine: the pattern loop or the music stream."""
        self._play_request += 1  # and any pack session still being built
        if self.music is not None:
            self.music.stop()
            self.music = None
        self._stop_follow()
        if self._task is not None and not self._task.done():
            self._task.cancel()
        self._task = None

    # -- internals ------------------------------------------------------------------------

    @callback
    def _async_on_link_lost(self) -> None:
        self._cancel_task()
        self._cancel_timer()
        self._cancel_ramp()
        self._cancel_live()
        self.playing = False
        self.paused = False
        for member in self.members:
            member._zero_local()
        self._changed()

    @callback
    def _async_on_library_changed(self) -> None:
        if self.item is not None and self.library.get(self.item.id) is None:
            self.item = None  # deleted while selected; keep playing the copy
        elif self.item is not None:
            self.item = self.library.get(self.item.id)
        self._changed()

    def _reset_position(self) -> None:
        for player in (self, *self.members):
            if player.on_position_reset is not None:
                player.on_position_reset()

    def _zero_outputs(self) -> None:
        """Switch off this toy and its group members."""
        self._zero_local()
        for member in self.members:
            member._zero_local()

    def _zero_local(self) -> None:
        for kind, index, _low, _high in self.pattern_outputs():
            self.toy.async_apply_output(kind, index, 0)
        self._smoothed.clear()

    def channel_plan(self, tracks: Iterable[str]) -> ChannelPlan:
        """Which track drives which output on this toy (cached)."""
        outputs = tuple((kind, index) for kind, index, _low, _high in self.pattern_outputs())
        key = (tuple(sorted(tracks)), outputs, self.adapt)
        if self._plan_key != key:
            self._plan_key = key
            self._plan = plan_channels(key[0], outputs, adapt=self.adapt)
        assert self._plan is not None
        return self._plan

    def _apply_values(
        self, values: dict[str, float], *, intensity: bool = False, smooth: bool = False
    ) -> None:
        """Drive the outputs from named values (live control, music, follow).

        ``intensity`` applies this toy's pattern intensity; group members
        get the same values through their own plan, range and intensity.
        """
        for member in self.members:
            member._apply_values(values, intensity=intensity, smooth=smooth)
        gain = (self.intensity / 100.0 if intensity else 1.0) * self._fade_factor
        plan = self.channel_plan(values)
        ranges = {(kind, index): (low, high) for kind, index, low, high in self.pattern_outputs()}
        alpha = 1.0 - 0.9 * self.smoothness / 100.0 if smooth else 1.0
        for channel in plan.channels:
            kind, index = channel.kind, channel.index
            if not self.output_enabled(kind):
                continue
            target = channel_value(channel, lambda track, _t: values.get(track), 0) * gain
            target *= self.output_gain.get(kind, 1.0)
            target = max(-1.0, min(1.0, float(target)))
            value = self._smoothed.get((kind, index), target)
            value += (target - value) * alpha
            self._smoothed[(kind, index)] = value
            low, high = ranges[(kind, index)]
            scale = high if value >= 0 else -low
            self.toy.async_apply_output(kind, index, value * scale)

    def _apply_frame(self, pattern: Pattern, time_ms: float) -> None:
        for member in self.members:
            member._apply_frame(pattern, time_ms)
        gain = self.intensity / 100.0 * self._fade_factor
        alpha = 1.0 - 0.9 * self.smoothness / 100.0
        plan = self.channel_plan(pattern.tracks)
        ranges = {(kind, index): (low, high) for kind, index, low, high in self.pattern_outputs()}
        for channel in plan.channels:
            kind, index = channel.kind, channel.index
            if not self.output_enabled(kind):
                continue
            low, high = ranges[(kind, index)]
            target = channel_value(channel, pattern.value_at, time_ms) * gain
            target *= self.output_gain.get(kind, 1.0)
            key = (kind, index)
            value = self._smoothed.get(key, target)
            value += (target - value) * alpha
            self._smoothed[key] = value
            scale = high if value >= 0 else -low
            self.toy.async_apply_output(kind, index, value * scale)

    def _end_of_cycle(self) -> Pattern | None:
        """Next pattern to play when a cycle ends, or None to stop.

        Ad-hoc patterns follow their own loop flag; library items follow the
        repeat mode (one: loop, all: next in the category, off: stop).
        """
        pattern = self.pattern
        assert pattern is not None
        if self._once:
            return None
        if self.item is None:
            if not pattern.loop:
                return None
        elif self.repeat == "all" and len(self._queue()) > 1:
            self.async_skip(1)
            return self.pattern
        elif self.repeat == "off":
            return None
        if pattern.generator:
            self.pattern = pattern_codec.generate(pattern.generator, seed=random.getrandbits(32))
        return self.pattern

    async def _async_loop(self) -> None:
        loop = asyncio.get_running_loop()
        next_tick = loop.time()
        while self.playing and self.toy.connected:
            pattern = self.pattern
            assert pattern is not None
            if not self.paused:
                self._apply_frame(pattern, self.position_ms)
                self.position_ms += TICK * 1000 * self.tempo / 100
                if self.position_ms >= pattern.duration_ms:
                    if self._end_of_cycle() is None:
                        self._apply_frame(pattern, pattern.duration_ms)
                        self.hass.async_create_task(self.async_stop(), f"{DOMAIN} pattern end")
                        return
                    self.position_ms %= max(1, (self.pattern or pattern).duration_ms)
                    self._reset_position()
                    self._changed()
            next_tick += TICK
            await asyncio.sleep(max(0.0, next_tick - loop.time()))
