"""Music mode: play an audio stream on a toy.

Any URL the media player gets (Music Assistant sends an MP3 "flow" stream,
the media browser a signed link to a local file) is decoded by ffmpeg into
three frequency bands — bass, mids, highs — at 8 kHz. Every 100 ms the
analyser turns the bands into pattern-like tracks, and the player sends them
through the same channel plan as patterns, so every toy uses what it has:

- ``vibrate``    bass and mids with a kick on every beat
- ``vibrate:1``  highs (a second motor, as on the Edge)
- ``rotate``     mids; the direction flips every 16 beats
- ``oscillate``  bass with strong beat pulses (thrusting toys)
- ``constrict``  the overall loudness over a couple of seconds (air pump)

Levels follow an automatic gain: each band is measured against its own
recent peak, so quiet and loud recordings both use the whole range.

Nothing is played aloud: the toy runs alongside the speakers, and a delay
setting lines it up with them (speakers buffer, the toy does not).
"""

from __future__ import annotations

from array import array
import asyncio
from collections.abc import Callable
import contextlib
import logging
import math
import sys
from urllib.parse import urlparse

_LOGGER = logging.getLogger(__name__)

RATE = 8000
BANDS = 3
FRAME_S = 0.1
FRAME_SAMPLES = int(RATE * FRAME_S)
FRAME_BYTES = FRAME_SAMPLES * BANDS * 2

#: 8 kHz mono -> [bass, mids, highs] as interleaved signed 16-bit samples
_BAND = "aformat=sample_fmts=s16:sample_rates=8000:channel_layouts=mono"
FILTER_GRAPH = (
    "[0:a]aformat=channel_layouts=mono,aresample=8000,asplit=3[a][b][c];"
    f"[a]lowpass=f=180,{_BAND}[l];"
    f"[b]highpass=f=250,lowpass=f=2000,{_BAND}[m];"
    f"[c]highpass=f=2500,{_BAND}[h];"
    "[l][m][h]amerge=inputs=3[out]"
)
ALLOWED_SCHEMES = ("http", "https")

PEAK_DECAY = 0.99  # per frame: the reference level halves in ~7 s
PEAK_FLOOR = 0.01  # never boost below -40 dBFS
SILENCE = 0.003  # overall level treated as silence
CURVE = 1.5  # expand: music is loud most of the time, keep contrast
BEAT_RATIO = 1.35
BEAT_GAP = 3  # frames between beats (at most ~3 per second)
PULSE_DECAY = 0.6
FLIP_EVERY = 16


class MusicError(Exception):
    """The stream cannot be played."""


def check_url(url: str) -> str:
    """Only network streams: ffmpeg would also open local files and devices."""
    if urlparse(url).scheme.lower() not in ALLOWED_SCHEMES:
        raise MusicError(f"unsupported URL: {url}")
    return url


def build_command(binary: str, url: str) -> list[str]:
    return [
        binary,
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-protocol_whitelist",
        "http,https,tcp,tls,crypto",
        "-i",
        url,
        "-vn",
        "-filter_complex",
        FILTER_GRAPH,
        "-map",
        "[out]",
        "-f",
        "s16le",
        "-acodec",
        "pcm_s16le",
        "pipe:1",
    ]


def _clamp(value: float) -> float:
    return 0.0 if value < 0.0 else 1.0 if value > 1.0 else value


class MusicAnalyzer:
    """PCM frames (3 bands) -> track values (pure logic)."""

    def __init__(self) -> None:
        self._peaks = [PEAK_FLOOR] * BANDS
        self._bass_average = 0.0
        self._previous_bass = 0.0
        self._since_beat = BEAT_GAP
        self._pulse = 0.0
        self._beats = 0
        self._direction = 1.0
        self._slow = 0.0

    def feed(self, frame: bytes) -> dict[str, float]:
        samples = array("h")
        samples.frombytes(frame)
        if sys.byteorder == "big":
            samples.byteswap()
        count = max(1, len(samples) // BANDS)
        rms = [
            math.sqrt(sum(value * value for value in samples[band::BANDS]) / count) / 32768.0
            for band in range(BANDS)
        ]
        bass_rms = rms[0]
        levels = []
        for band, value in enumerate(rms):
            self._peaks[band] = max(value, self._peaks[band] * PEAK_DECAY, PEAK_FLOOR)
            levels.append(_clamp(value / self._peaks[band]) ** CURVE)
        if max(rms) < SILENCE:
            levels = [0.0] * BANDS
        bass, mids, highs = levels

        # beats: the bass jumps well above its recent average
        self._since_beat += 1
        self._pulse *= PULSE_DECAY
        if (
            levels[0] > 0
            and bass_rms > self._bass_average * BEAT_RATIO
            and bass_rms > self._previous_bass
            and self._since_beat >= BEAT_GAP
        ):
            self._since_beat = 0
            self._pulse = 1.0
            self._beats += 1
            if self._beats % FLIP_EVERY == 0:
                self._direction = -self._direction
        self._bass_average += (bass_rms - self._bass_average) * 0.1
        self._previous_bass = bass_rms

        overall = max(levels)
        self._slow += (overall - self._slow) * 0.05
        return {
            "vibrate": _clamp(0.7 * bass + 0.3 * mids + 0.3 * self._pulse),
            "vibrate:1": highs,
            "rotate": mids * self._direction,
            "oscillate": _clamp(0.5 * bass + self._pulse),
            "constrict": _clamp(self._slow),
        }


class MusicSession:
    """One stream: ffmpeg, real-time pacing, delay, pause."""

    def __init__(
        self,
        binary: str,
        url: str,
        *,
        on_values: Callable[[dict[str, float]], None],
        on_end: Callable[[str | None], None],
        delay_s: Callable[[], float],
    ) -> None:
        self.url = check_url(url)
        self._command = build_command(binary, url)
        self._on_values = on_values
        self._on_end = on_end
        self._delay_s = delay_s
        self._process: asyncio.subprocess.Process | None = None
        self._task: asyncio.Task[None] | None = None
        self._running = asyncio.Event()
        self._running.set()
        self._generation = 0
        self._stopped = False
        #: seconds of audio analysed (for the media player's progress)
        self.position_s = 0.0

    @property
    def paused(self) -> bool:
        return not self._running.is_set()

    async def async_start(self) -> None:
        try:
            self._process = await asyncio.create_subprocess_exec(
                *self._command,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except OSError as err:
            raise MusicError(f"cannot start ffmpeg: {err}") from err
        self._task = asyncio.get_running_loop().create_task(self._async_run())

    def pause(self) -> None:
        # stop reading: the pipe fills up, ffmpeg and the stream wait
        self._running.clear()
        self._generation += 1  # drop values still waiting for their delay

    def resume(self) -> None:
        self._running.set()

    def stop(self) -> None:
        """Stop at once; ffmpeg is terminated in the background."""
        self._stopped = True
        self._generation += 1
        self._running.set()
        if self._task is not None:
            self._task.cancel()

    async def async_stop(self) -> None:
        self.stop()
        if self._task is not None:
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
        await self._async_kill()

    async def _async_kill(self) -> None:
        process = self._process
        if process is None or process.returncode is not None:
            return
        process.terminate()
        try:
            await asyncio.wait_for(process.wait(), 3)
        except TimeoutError:
            process.kill()
            await process.wait()

    def _emit(self, generation: int, values: dict[str, float]) -> None:
        if generation == self._generation:
            self._on_values(values)

    def _finish(self, generation: int, error: str | None) -> None:
        if generation == self._generation and not self._stopped:
            self._stopped = True
            self._on_end(error)

    async def _async_run(self) -> None:
        loop = asyncio.get_running_loop()
        process = self._process
        assert process is not None
        assert process.stdout is not None
        analyzer = MusicAnalyzer()
        next_at: float | None = None
        error: str | None = None
        try:
            while True:
                if not self._running.is_set():
                    await self._running.wait()
                    next_at = None  # re-anchor the clock after a pause
                try:
                    frame = await process.stdout.readexactly(FRAME_BYTES)
                except asyncio.IncompleteReadError:
                    break
                now = loop.time()
                if next_at is None or next_at < now - 0.5:
                    next_at = now  # start, resume or a network stall
                values = analyzer.feed(frame)
                loop.call_at(next_at + self._delay_s(), self._emit, self._generation, values)
                self.position_s += FRAME_S
                next_at += FRAME_S
                await asyncio.sleep(max(0.0, next_at - loop.time()))
            await process.wait()
            if process.returncode:
                assert process.stderr is not None
                detail = (await process.stderr.read()).decode(errors="replace").strip()
                error = detail.splitlines()[-1] if detail else f"ffmpeg exit {process.returncode}"
                _LOGGER.warning("Music stream %s failed: %s", self.url, error)
        finally:
            await self._async_kill()
        # the last frames are still waiting for their delay
        end_at = (next_at or loop.time()) + self._delay_s()
        loop.call_at(end_at, self._finish, self._generation, error)
