"""Pattern playback for one toy (format v2).

Every pattern — generated, from the pack, imported or typed — plays through
the same loop: every TICK the current position is sampled per output track,
shaped by the user's modifiers and sent through ``Toy.async_apply_output``
(which caps, scales and coalesces). Modifiers:

- intensity: gain in percent (the toy's max level still applies on top);
- tempo: playback speed in percent;
- smoothness: low-pass filter on the output values.

Playback stops when the link drops and never resumes by itself.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterable
import logging
import random
from typing import Any, Literal

from homeassistant.components.ffmpeg import get_ffmpeg_manager
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later

from . import pattern_codec
from .channels import ChannelPlan, channel_value, plan_channels
from .const import DOMAIN
from .library import CATEGORY_GENERATED, CATEGORY_USER, LibraryItem, PatternLibrary
from .music import MusicSession
from .pattern_model import Pattern, from_levels
from .toy import Toy

_LOGGER = logging.getLogger(__name__)

TICK = 0.1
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
        self.playing = False
        self.paused = False
        self.position_ms = 0.0
        self._outputs_enabled: dict[str, bool] = {}
        self._smoothed: dict[tuple[str, int], float] = {}
        self._task: asyncio.Task[None] | None = None
        self._timer_unsub: CALLBACK_TYPE | None = None
        self._live_unsub: CALLBACK_TYPE | None = None
        self._plan_key: tuple[Any, ...] | None = None
        self._plan: ChannelPlan | None = None
        #: fit tracks to the toy's outputs (channels.py); off: direct matches only
        self.adapt = True
        #: music mode (music.py): the stream being analysed and what it is
        self.music: MusicSession | None = None
        self.music_title: str | None = None
        self.music_artist: str | None = None
        self.music_image: str | None = None
        #: how long the toy waits for the speakers
        self.music_delay_ms = 0.0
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
        self._cancel_task()
        self._cancel_timer()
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

    @callback
    def _changed(self) -> None:
        self.toy.async_notify()

    # -- control ----------------------------------------------------------------------

    @callback
    def async_play(
        self,
        target: LibraryItem | Pattern,
        *,
        minutes: float | None = None,
        once: bool = False,
        start_ms: float = 0.0,
    ) -> None:
        """Start a library item or an ad-hoc pattern from the beginning.

        ``minutes`` arms an automatic stop (a running timer is kept otherwise);
        ``once`` plays a single cycle whatever the repeat mode.
        """
        self.toy.require_link()
        if self.music is not None:
            self.music.stop()
            self.music = None
        if isinstance(target, LibraryItem):
            self.item, pattern = target, target.pattern
        else:
            self.item, pattern = None, target
        if pattern.generator:
            pattern = pattern_codec.generate(pattern.generator, seed=random.getrandbits(32))
        self.pattern = pattern
        self.position_ms = max(0.0, float(start_ms)) % pattern.duration_ms
        self.playing = True
        self.paused = False
        self._once = once
        self._smoothed.clear()
        if minutes:
            self._cancel_timer()
            self._timer_unsub = async_call_later(self.hass, minutes * 60.0, self._async_time_up)
        if self._task is None or self._task.done():
            # not eager: a very short pattern may switch patterns on its first
            # tick, which must not re-enter here before _task is assigned
            self._task = self.hass.async_create_background_task(
                self._async_loop(), f"{DOMAIN} pattern {self.toy.address}", eager_start=False
            )
        self._reset_position()
        self._changed()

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
        if self.playing and not self.paused and self.toy.connected:
            self._apply_values(values, gain=self.intensity / 100.0, smooth=True)

    @callback
    def _on_music_end(self, error: str | None) -> None:
        self.music = None
        if self.playing and self.pattern is None:
            self.playing = False
            self.paused = False
            if self.toy.connected:
                self._zero_outputs()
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
        if self.playing and (self.pattern is not None or self.music is not None):
            self.async_set_paused(False)
        elif self.item is not None:
            self.async_play(self.item)
        elif self.custom_levels:
            self.async_play_sequence(self.custom_levels)
        else:
            self.async_play(self.library.items(CATEGORY_GENERATED)[0])

    @callback
    def async_stop_patterns(self) -> None:
        """Stop playback and switch off what the pattern drove."""
        self._cancel_timer()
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
        self._cancel_live()
        self._cancel_task()
        self.playing = False
        self.paused = False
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

    def _queue(self) -> list[LibraryItem]:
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
        self.intensity = max(0.0, min(100.0, float(value)))
        self._changed()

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
        self.async_stop_patterns()
        vibrator = next(
            (int(o["index"]) for o in self.toy.level_outputs if o["type"] == "vibrate"), None
        )
        if vibrator is None:
            return
        self.toy.async_set_level("vibrate", vibrator, level)
        self._timer_unsub = async_call_later(self.hass, minutes * 60.0, self._async_time_up)

    @callback
    def _async_time_up(self, _now: Any) -> None:
        self._timer_unsub = None
        self.hass.async_create_task(self.async_stop(), f"{DOMAIN} timer stop")

    @callback
    def _cancel_timer(self) -> None:
        if self._timer_unsub is not None:
            self._timer_unsub()
            self._timer_unsub = None

    @callback
    def _cancel_task(self) -> None:
        """Stop the playback engine: the pattern loop or the music stream."""
        if self.music is not None:
            self.music.stop()
            self.music = None
        if self._task is not None and not self._task.done():
            self._task.cancel()
        self._task = None

    # -- internals ------------------------------------------------------------------------

    @callback
    def _async_on_link_lost(self) -> None:
        self._cancel_task()
        self._cancel_timer()
        self._cancel_live()
        self.playing = False
        self.paused = False

    @callback
    def _async_on_library_changed(self) -> None:
        if self.item is not None and self.library.get(self.item.id) is None:
            self.item = None  # deleted while selected; keep playing the copy
        elif self.item is not None:
            self.item = self.library.get(self.item.id)
        self._changed()

    def _reset_position(self) -> None:
        if self.on_position_reset is not None:
            self.on_position_reset()

    def _zero_outputs(self) -> None:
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
        self, values: dict[str, float], *, gain: float = 1.0, smooth: bool = False
    ) -> None:
        """Drive the outputs from named values (live control, music)."""
        plan = self.channel_plan(values)
        ranges = {(kind, index): (low, high) for kind, index, low, high in self.pattern_outputs()}
        alpha = 1.0 - 0.9 * self.smoothness / 100.0 if smooth else 1.0
        for channel in plan.channels:
            kind, index = channel.kind, channel.index
            if not self.output_enabled(kind):
                continue
            target = channel_value(channel, lambda track, _t: values.get(track), 0) * gain
            target = max(-1.0, min(1.0, float(target)))
            value = self._smoothed.get((kind, index), target)
            value += (target - value) * alpha
            self._smoothed[(kind, index)] = value
            low, high = ranges[(kind, index)]
            scale = high if value >= 0 else -low
            self.toy.async_apply_output(kind, index, value * scale)

    def _apply_frame(self, pattern: Pattern, time_ms: float) -> None:
        gain = self.intensity / 100.0
        alpha = 1.0 - 0.9 * self.smoothness / 100.0
        plan = self.channel_plan(pattern.tracks)
        ranges = {(kind, index): (low, high) for kind, index, low, high in self.pattern_outputs()}
        for channel in plan.channels:
            kind, index = channel.kind, channel.index
            if not self.output_enabled(kind):
                continue
            low, high = ranges[(kind, index)]
            target = channel_value(channel, pattern.value_at, time_ms) * gain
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
