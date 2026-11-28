"""Music mode: audio analysis and playing a stream on a toy."""

from __future__ import annotations

from array import array
import math
import shutil
from unittest.mock import patch
import wave

from homeassistant.const import STATE_IDLE, STATE_PAUSED, STATE_PLAYING
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
import pytest

from custom_components.lovense_wevibe import music
from custom_components.lovense_wevibe.music import (
    FRAME_SAMPLES,
    MusicAnalyzer,
    MusicError,
    check_url,
)

from .conftest import LOVENSE_ADDRESS, FakeRadio, setup_toy, wait_for

PLAYER = "media_player.lovense_lush_patterns"


def frame(bass: float, mids: float = 0.0, highs: float = 0.0) -> bytes:
    """One analysis frame with a sine of the given amplitude in each band."""
    samples = array("h")
    for n in range(FRAME_SAMPLES):
        wave_value = math.sin(n / 3)
        for level in (bass, mids, highs):
            samples.append(int(level * 32767 * wave_value))
    return samples.tobytes()


def test_silence_is_still() -> None:
    analyzer = MusicAnalyzer()
    values = analyzer.feed(frame(0.0))
    assert all(value == 0 for value in values.values())
    assert set(values) == {"vibrate", "vibrate:1", "rotate", "oscillate", "constrict"}


def test_bands_drive_their_tracks() -> None:
    analyzer = MusicAnalyzer()
    for _ in range(5):
        values = analyzer.feed(frame(0.0, mids=0.5))
    assert values["rotate"] > 0.9  # mids at their own peak
    assert values["vibrate:1"] == 0
    assert values["vibrate"] == pytest.approx(0.3, abs=0.05)


def test_beats_kick_and_flip_rotation() -> None:
    analyzer = MusicAnalyzer()
    kicks = []
    flips = 0
    direction = 1
    for step in range(200):
        bass = 0.8 if step % 5 == 0 else 0.1  # a kick every half second
        values = analyzer.feed(frame(bass, mids=0.3))
        kicks.append(values["oscillate"] > 0.9)
        if values["rotate"] * direction < 0:
            flips += 1
            direction = -direction
    assert sum(kicks[20:]) >= 30  # nearly every kick is a beat
    assert flips == sum(kicks) // 16  # rotation turns around every 16 beats


def test_only_network_streams() -> None:
    assert check_url("http://ma.local:8097/flow/abc.mp3")
    for url in ("file:///config/secrets.yaml", "/dev/zero", "concat:a|b"):
        with pytest.raises(MusicError):
            check_url(url)


def _write_wav(path, seconds: float) -> None:
    rate = 8000
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        data = array(
            "h",
            (
                int(20000 * math.sin(2 * math.pi * 80 * n / rate))
                for n in range(int(rate * seconds))
            ),
        )
        out.writeframes(data.tobytes())


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
async def test_play_music_on_a_toy(hass: HomeAssistant, radio: FakeRadio, tmp_path) -> None:
    entry = await setup_toy(hass, radio)
    client = radio.client(LOVENSE_ADDRESS)
    player = entry.runtime_data.player
    sound = tmp_path / "bass.wav"
    _write_wav(sound, 1.5)
    original = music.build_command

    def local_file(binary: str, url: str) -> list[str]:
        command = original("ffmpeg", url)
        command[command.index("-i") + 1] = str(sound)
        index = command.index("-protocol_whitelist")
        del command[index : index + 2]
        return command

    with patch.object(music, "build_command", local_file):
        await hass.services.async_call(
            "media_player",
            "play_media",
            {
                "entity_id": PLAYER,
                "media_content_type": "music",
                "media_content_id": "http://ma.local:8097/flow/session.mp3",
                "extra": {"metadata": {"title": "Bass line", "artist": "Test"}},
            },
            blocking=True,
        )
        state = hass.states.get(PLAYER)
        assert state.state == STATE_PLAYING
        assert state.attributes["media_title"] == "Bass line"
        assert state.attributes["media_artist"] == "Test"
        await wait_for(
            lambda: any(w.startswith(b"Vibrate:") and w != b"Vibrate:0;" for w in client.writes)
        )

        await hass.services.async_call(
            "media_player", "media_pause", {"entity_id": PLAYER}, blocking=True
        )
        assert hass.states.get(PLAYER).state == STATE_PAUSED
        await wait_for(lambda: client.writes[-1] == b"Vibrate:0;")
        await hass.services.async_call(
            "media_player", "media_play", {"entity_id": PLAYER}, blocking=True
        )
        assert hass.states.get(PLAYER).state == STATE_PLAYING

        # the stream ends: the toy stops and the player is idle again
        await wait_for(lambda: not player.playing, timeout=5)
        await hass.async_block_till_done()
        assert hass.states.get(PLAYER).state == STATE_IDLE
        assert client.writes[-1] == b"Vibrate:0;"


async def test_play_music_stopped_by_a_pattern(
    hass: HomeAssistant, radio: FakeRadio, tmp_path
) -> None:
    entry = await setup_toy(hass, radio)
    player = entry.runtime_data.player

    class FakeSession:
        url = "http://x/y.mp3"
        position_s = 0.0
        stopped = False

        def __init__(self, *args, **kwargs) -> None:
            pass

        async def async_start(self) -> None:
            pass

        def pause(self) -> None:
            pass

        def resume(self) -> None:
            pass

        def stop(self) -> None:
            FakeSession.stopped = True

    with patch("custom_components.lovense_wevibe.pattern_player.MusicSession", FakeSession):
        await player.async_play_music("http://x/y.mp3", title="Song")
        assert player.title == "Song"
        player.async_play_default()  # resume: still music
        assert player.music is not None
        player.async_skip(1)  # a pattern replaces the music
        assert FakeSession.stopped
        assert player.music is None
        assert player.pattern is not None


async def test_play_media_rejects_unknown(hass: HomeAssistant, radio: FakeRadio) -> None:
    await setup_toy(hass, radio)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            "media_player",
            "play_media",
            {"entity_id": PLAYER, "media_content_type": "music", "media_content_id": "nope"},
            blocking=True,
        )


async def test_browse_includes_media_sources(
    hass: HomeAssistant, radio: FakeRadio, hass_ws_client, tmp_path
) -> None:
    hass.config.media_dirs = {"local": str(tmp_path)}
    await setup_toy(hass, radio)
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id({"type": "media_player/browse_media", "entity_id": PLAYER})
    result = (await ws.receive_json())["result"]
    ids = [child["media_content_id"] for child in result["children"]]
    assert any(media_id.startswith("media-source://") for media_id in ids)
    assert "category:generated" in ids
