# Lovense & WeVibe for Home Assistant

> 📖 [Русская версия](README.ru.md) · [Supported devices](SUPPORTED_DEVICES.md)

Home Assistant integration that controls Bluetooth toys (Lovense, WeVibe)
through local Bluetooth adapters **and ESPHome Bluetooth proxies** — with a
native pattern player, a preset library, safety timers and full RU/EN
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
- **Pattern player** (`media_player`): play / pause / stop, intensity
  as volume (a global power scale: air and rotation fall off quadratically and
  cut out below 10 %), a progress bar, next/previous preset, and a built-in
  media library listing saved presets and wave/pulse/ramp/random/random-preset modes.
- **Patterns**: generated modes (wave, pulse, ramp, random walk, custom
  sequence, random preset), per-output switches («vibration in pattern»,
  «air in pattern»…), custom sequences as a text entity, and a preset library
  persisted across restarts.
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
| `number` | Vibration, Rotation, Air level, Oscillation (per output), Position / Position move time (strokers), Pattern intensity / step time / smoothness |
| `media_player` | Patterns (play/pause/stop, volume = power scale, media library) |
| `button` | Stop, Power off, Save preset |
| `sensor` | Battery (keeps the last value while the toy is off) |
| `binary_sensor` | Connected |
| `switch` | Which outputs take part in patterns (toys with several output types) |
| `text` | Pattern sequence (e.g. `5,0,10,0`) |

Model, model code and firmware are shown on the device page. Output sliders
always start at 0 and return to 0 when the toy disconnects.

## Patterns and presets

1. Load a built-in pattern from the catalog (100 original patterns),
   type a sequence into the text entity, or import a community funscript:
   `tools/import_community_pattern.py --list` / `--catalog "Wave 01"` /
   `--url <funscript>` (see below).
2. **Save preset** stores it (auto-named, persisted in `.storage`).
3. The player plays it: media library, next/previous track, progress bar,
   pause freezes the position and silences the toy, resume continues.

## Actions

All actions target toys by device:

- `lovense_wevibe.stop` — stop every output and pattern.
- `lovense_wevibe.vibrate_for` — vibrate at `level` for `minutes`, then stop
  automatically (sleep-safety timer).
- `lovense_wevibe.play_sequence` — play `pattern: "5,0,10"` once with
  `step_time` seconds per step, then stop.

```yaml
action: lovense_wevibe.vibrate_for
data:
  device_id: 0123456789abcdef0123456789abcdef
  level: 8
  minutes: 20
```

The standalone [tools/import_community_pattern.py](tools/import_community_pattern.py)
loads the built-in pattern pack (`--list`, `--catalog <name or number>`) and
imports Funscript/CSV by URL (`--url`).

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
automations target (e.g. "pause every media player").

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
