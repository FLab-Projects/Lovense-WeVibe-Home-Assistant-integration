# Lovense & WeVibe for Home Assistant

> 📖 [Русская версия](README.ru.md) · [Supported devices](SUPPORTED_DEVICES.md)

Home Assistant integration that controls Bluetooth toys (Lovense, WeVibe)
through local Bluetooth adapters **and ESPHome Bluetooth proxies** — with a
native pattern player, a shared pattern library, safety timers and full RU/EN
localization. No cloud, no phone app, everything stays in your network.


> **Not affiliated with or endorsed by Lovense (Hytto Ltd.) or We-Vibe (Wow Tech Group).** Controls genuine, purchased devices; protocol knowledge from the open Buttplug project.
Built on the [Buttplug](https://buttplug.io) protocol work
(BSD 3-Clause — see [NOTICE](NOTICE)).

## Features

- **Discovery**: toys are found by BLE advertisement (name, manufacturer data
  and GATT service UUIDs) and added in a few taps; identification happens via
  the Lovense `DeviceType;` handshake (model + firmware auto-detected).
- **Direct control**: sliders for vibration / rotation / air (constriction),
  oscillation, stroker position — each with its own range and per-device
  «Maximum level» option.
- **Pattern library** shared by all toys: 4 generated patterns, a pack of 100
  originals and your own — imported from funscript, Lovense patterns, CSV,
  share codes, or typed as `5,10,0`. Pick one with the «Pattern» select or the
  media library; one pattern plays on any toy (tracks for vibration, rotation,
  air, oscillation, scaled to each toy).
- **Pattern player** (`media_player`): play / pause / stop, volume as overall
  power, intensity / tempo / smoothness, next/previous, shuffle, repeat
  (one = loop, all = through the folder), progress bar.
- **Music**: the toy plays any audio — from Music Assistant (the toy appears
  there as a player), the media browser or a stream URL. Bass, mids, highs
  and beats drive vibration, rotation, thrusting and air.
- **Safety first**: a per-toy maximum level that every control obeys,
  `vibrate_for` with automatic stop, outputs stopped when Home Assistant
  shuts down, and nothing ever resumes on its own after a reconnect.
- **Works while the toy is off**: entities are created from the stored model
  and become available as soon as the toy is switched on; reconnects are
  automatic.
- **Multi-device, multi-proxy**: any number of toys; Home Assistant routes each
  connection through the best adapter or proxy with a free slot.
- **Optional Buttplug server** for games and video-sync players (off by
  default, local network only, optional token).

## Supported devices

Lovense (36 models: Nora, Max, Edge, Lush, Hush, Domi, Diamo, Ridge, Gush,
Flexer and more) and WeVibe (16-bit, 8-bit and Chorus families) — the full
table with per-device outputs is in
[SUPPORTED_DEVICES.md](SUPPORTED_DEVICES.md).

## Requirements

- Home Assistant 2026.10+ (Python 3.14).
- A supported Lovense / We-Vibe device (tested with Lovense Nora and Max 2).
- A Bluetooth radio visible to HA: a built-in adapter or an **ESPHome
  Bluetooth Proxy** (recommended — place one near where the toy is used).
- For ESPHome proxies, **active** mode is required (connections) and active
  scanning helps Lovense advertisements arrive reliably:

```yaml
esp32_ble_tracker:
  scan_parameters:
    active: true
bluetooth_proxy:
  active: true
```

### Several Bluetooth proxies

Works out of the box: every connection attempt goes through the adapter or
proxy that hears the toy best **and** has a free connection slot.

- A BLE connection cannot roam. Carry the toy to another room and the link
  stays on the first proxy until it drops; the integration then reconnects
  through the nearest one, typically within a few seconds.
- Each connected toy keeps **one connection slot** busy (ESPHome proxies have
  3 by default, `connection_slots` raises it). When every proxy near the toy is
  full, a repair issue tells you so.
- ESP32 boards share one 2.4 GHz radio between Wi-Fi and Bluetooth; an
  Ethernet proxy (e.g. Olimex ESP32-POE) is the most robust choice.

## Installation

### HACS / Marketplace (recommended)

On Home Assistant 2026.11+ the built-in **Marketplace** (Settings →
Marketplace) replaces HACS; both use the same catalog. To install:

1. Add this repository as a custom repository (category **Integration**).
2. Install **Lovense & WeVibe** and restart Home Assistant.
3. Settings → Devices & Services → Add Integration → **Lovense & WeVibe**.
4. Power the toy on — it is discovered automatically under Devices & Services.

### Manual

Copy `custom_components/lovense_wevibe/` into `<config>/custom_components/lovense_wevibe/`
and restart Home Assistant.

## Entities

| Platform | Entities |
|---|---|
| `number` | Vibration, Rotation, Air level, Oscillation (per output), Position / Position move time (strokers), Pattern intensity / tempo / smoothness, Music delay |
| `select` | Pattern (choosing one plays it) |
| `media_player` | Patterns and music (play/pause/stop, volume = power scale, shuffle/repeat, media library) |
| `button` | Stop, Power off, Save pattern |
| `sensor` | Battery (keeps the last value while the toy is off) |
| `binary_sensor` | Connected |
| `switch` | Adapt patterns to the toy; which outputs take part in patterns (toys with several output types) |
| `text` | Pattern sequence (e.g. `5,0,10,0`) |

Model, model code and firmware are shown on the device page. Output sliders
always start at 0 and return to 0 when the toy disconnects.

## Patterns

One library serves every toy, in three folders: **My patterns**,
**Generated** (wave, pulse, ramp, random) and the **Pattern pack** (100
originals). Built-in names follow the Home Assistant server language.

- **Play**: the «Pattern» select, the media library, or `play_pattern`.
- **Shape it live**: intensity (gain), tempo (playback speed) and smoothness;
  the toy's maximum level always applies on top.
- **Make your own**: type levels into «Pattern sequence» and press
  «Save pattern».
- **Import**: device page → *Configure* → *Import a pattern* (upload a file or
  paste a link), or the `import_pattern` action. Importing never starts
  playback.

Supported formats (detected automatically):

| Format | Notes |
|---|---|
| Funscript (`.funscript`) | intensity from stroke **speed** (vibrators) or **position** (strokers, pumps); `*.twist.funscript` becomes rotation |
| Lovense Pattern | `V:1;F:v,r;S:100#20;10;5` (as one string, or JSON with `rule`/`strength`) |
| Lovense PatternV2 | JSON with `actions: [{ts, pos}]` |
| CSV | `time_ms,value` rows or one value per row (0-1, 0-20 or 0-100) |
| Sequence | `5,10,0` — levels 0-20, 0.5 s per step at 100 % tempo |
| Share code | `LWP1:…` from `export_pattern`, or the integration's JSON |

Pattern format v2 keeps keyframe tracks (`vibrate`, `rotate`, `constrict`,
`oscillate`, or per motor such as `vibrate:1`) with values 0-1 and step,
linear or ease interpolation — see
[pattern_model.py](custom_components/lovense_wevibe/pattern_model.py).

## Pattern Studio

A sidebar panel installed with the integration (each user can hide it in
their profile). *Patterns* in the header opens the library; built-in
patterns are read-only — *Duplicate* makes your own copy.

- Each track is a lane: click to add a point, drag to move it, double-click
  (or Delete) to remove it, arrow keys nudge the selected point; set a point's
  exact time, value and transition (line, smooth, step) below the lanes.
- Choose a toy in the header and press *Preview*: the pattern plays from the
  editor with a moving cursor; edits reach the toy half a second later without
  restarting. Preview stops 30 seconds after the last change, when you leave
  the page, or with *Stop*. The toy's maximum level always applies.
- *Record*: press and move on the pad — higher is stronger, left/right
  turns rotation on toys that rotate. The toy follows your finger while you
  record (switch it off with *Feel it on the toy*), and the recording runs
  until you stop it, up to 2 hours. The result opens as a new pattern.
- *Draw* mode: drag along a lane and the stroke replaces the points under it.
- *Length* sets the pattern's duration in seconds: shorter cuts the end,
  longer holds the last level; with *Stretch* every point is scaled instead.
- *Import* takes a .funscript, .json, .csv or Lovense pattern file (or drop
  the file anywhere on the panel); administrators can also paste a link.
  *From audio* turns a music track's loudness into intensity — the audio is
  analysed in the browser and never uploaded.
- *Share* shows the share code (copy), the Lovense pattern text and
  downloads as JSON or funscript.
- Dialogs, colours and fonts follow the Home Assistant theme; no browser
  pop-ups.

## One pattern, any toy

Patterns describe tracks (vibration, rotation, constriction, oscillation),
not a particular toy, and every toy plays every pattern:

- a track with a matching output plays as written (`vibrate` drives every
  vibrator, `vibrate:1` only the second);
- a track the toy has no output for moves to a free output of another kind —
  a Nora pattern's rotation drives a Max's air pump, a Max pattern's
  constriction turns a Nora's head, a second vibrator's track a rotation;
- outputs still without a track follow the main one, so a plain vibration
  pattern moves the whole toy. The air pump gets a two-second average
  rather than every flicker; rotation's direction counts only on rotation.

The studio shows under the toolbar how the pattern lands on the chosen toy.
Turn the toy's *Adapt patterns* switch off to play tracks only on their own
outputs (everything else stays still), or switch a single output off with
its «… in patterns» switch.

## Music

The patterns player also plays sound — not aloud, on the toy. Give it any
audio (an MP3/AAC/FLAC stream, internet radio, a file from *Media*) and every
100 ms the sound is split into bass, mids and highs:

| Track | From the music |
|---|---|
| Vibration | bass and mids, a kick on every beat |
| Second vibrator | highs |
| Rotation | mids; turns around every 16 beats |
| Oscillation (thrusting) | bass with strong beat pulses |
| Air | overall loudness over a couple of seconds |

Each band follows its own automatic gain, so quiet and loud recordings use
the whole range; *Pattern intensity*, *Pattern smoothness*, the maximum level
and *Adapt patterns* apply as for patterns.

**Music Assistant.** In MA: *Settings → Player providers → Add → Home
Assistant media players* (needs the Home Assistant plugin provider), then
tick the toy's *Patterns* player. The toy is now a player in MA: queue, radio,
your streaming services. To hear the music at the same time, add the toy and
your speakers to a *Universal group* in MA. MA cannot sync players of
different kinds, and speakers buffer audio, so set the toy's **Music delay**
(0–5 s, in the device's configuration) until the beats line up — start
around 500 ms for most speakers and move in 100 ms steps.

**Without MA**: open the toy's *Patterns* player → *Browse media* → *Media*,
or call `media_player.play_media` with a stream URL:

```yaml
action: media_player.play_media
target:
  entity_id: media_player.lovense_nora_patterns
data:
  media_content_type: music
  media_content_id: https://example.com/radio.mp3
```

Decoding uses Home Assistant's ffmpeg (part of every installation) at 8 kHz
mono, a few percent of one CPU core on a Raspberry Pi; only `http(s)` URLs
are accepted. Pause holds the stream; stop, a pattern, or the end of the
stream switch the toy off.

## Actions

Toy actions target devices:

- `lovense_wevibe.play_pattern` — a library pattern (name or id), a share
  code, a Lovense pattern or `5,10,0`; optional `intensity`, `tempo`,
  `minutes` (automatic stop) and `loop: false` (play once).
- `lovense_wevibe.vibrate_for` — vibrate at `level` for `minutes`, then stop.
- `lovense_wevibe.stop` — stop every output and pattern.

Library actions:

- `lovense_wevibe.import_pattern` — from `url` or `content`; returns the new
  pattern's id and name.
- `lovense_wevibe.export_pattern` — `share_code`, `json`, `funscript` or
  `lovense`; returns the content.
- `lovense_wevibe.delete_pattern` — remove one of your patterns.

```yaml
action: lovense_wevibe.play_pattern
data:
  device_id: 0123456789abcdef0123456789abcdef
  pattern: Wave
  intensity: 60
  minutes: 20
```

## Buttplug server (games, video sync)

Buttplug clients — games with Buttplug support, script players — can control
the toys connected to Home Assistant, exactly like Intiface Central:

1. Settings → Devices & Services → Add Integration → **Lovense & WeVibe** →
   *Enable the Buttplug server*.
2. Point the client at `ws://<home-assistant-ip>:12345`.

The server listens on **its own port**, never on Home Assistant's, so it is not
reachable through Home Assistant Cloud or your reverse proxy. By default it
accepts local-network clients only; the options can additionally require a
secret token in the URL (the full URL is shown there). Every value obeys the
toy's maximum level, and everything a client started is stopped when it
disconnects. Buttplug itself has no authentication — keep it on a trusted
network.

## Performance

Idle load is negligible: one battery read per minute per connected toy,
which doubles as the keep-alive. Output changes are coalesced: a burst of
values (a fast slider, a game sending 60 updates per second) is sent at most
20 times per second, latest value wins, so a proxy queue never builds up.
Generated patterns send only changed levels. The heavy part of a proxy is its
own active scanning, not this integration.

## Privacy

Home Assistant records every state change and may expose new entities to
voice assistants. To keep the toys out of history and the logbook, exclude
their entities (the defaults start with the model name, e.g.
`number.lovense_lush_vibration`, `media_player.wevibe_bloom_patterns`):

```yaml
recorder:
  exclude:
    entity_globs:
      - "*.lovense_*"
      - "*.wevibe_*"
logbook:
  exclude:
    entity_globs:
      - "*.lovense_*"
      - "*.wevibe_*"
```

Adjust the globs if you renamed the devices. Also check *Settings → Voice
assistants → Expose* and keep the toys out of areas and groups that broad
automations target (e.g. "pause every media player"). In Music Assistant,
add only the toys you want to see there — MA shows its players to everyone
who uses it.

## Screenshots

**Controls** — sliders, per-output pattern toggles and the pattern player:

![Controls](images/controls.png)

**Sensors** — battery with charge history and the «Connected» binary sensor:

![Sensors](images/sensors.png)

**Diagnostics** — resolved model and firmware version:

![Diagnostics](images/diagnostic.png)

## Localization

Configuration flow, options, services and entity names are localized:
English and Russian (`translations/`). The language follows the
user profile.

## Development

Tests run against a real Home Assistant (pytest-homeassistant-custom-component)
with a simulated radio:

```bash
python3.14 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
ruff check . && ruff format --check . && pytest
```

CI also runs hassfest and the HACS validation. See
[CONTRIBUTING.md](CONTRIBUTING.md) for the architecture and how to add a brand.

## License & attribution

BSD 3-Clause. Protocol logic and device tables are derived from
[Buttplug](https://buttplug.io) (© Nonpolynomial Labs, LLC, BSD 3-Clause) —
see [LICENSE](LICENSE) and [NOTICE](NOTICE).

## Releasing via HACS

1. Update [CHANGELOG.md](CHANGELOG.md).
2. Publish a GitHub release tagged `vX.Y.Z` — the
   [release workflow](.github/workflows/release.yml) stamps the version into
   the manifest, builds `lovense_wevibe.zip` and attaches it
   (`zip_release: true`, `filename` in [hacs.json](hacs.json)).
