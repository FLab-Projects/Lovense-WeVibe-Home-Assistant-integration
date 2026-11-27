# Lovense & WeVibe for Home Assistant

> 📖 [Русская версия](README.ru.md) · [Supported devices](SUPPORTED_DEVICES.md)

Home Assistant integration that controls Bluetooth toys (Lovense, WeVibe)
through local Bluetooth adapters **and ESPHome Bluetooth proxies** — with a
native pattern player, a preset library, safety timers and full RU/EN
localization. No cloud, no phone app, everything stays in your network.


> **Not affiliated with or endorsed by Lovense (Hytto Ltd.) or We-Vibe (Wow Tech Group).** Controls genuine, purchased devices; protocol knowledge from the open Buttplug project.
Built on the [Buttplug](https://buttplug.io) protocol specification
(BSD 3-Clause — see [LICENSE](LICENSE)).

## Features

- **Discovery**: toys are found by BLE advertisement (name, manufacturer data
  and GATT service UUIDs) and added in a few taps; identification happens via
  the Lovense `DeviceType;` handshake (model + firmware auto-detected).
- **Direct control**: sliders for vibration / rotation / air (constriction),
  oscillation, stroker position — each with its own range and per-device
  «Maximum level» option.
- **Pattern player** (`media_player`): play / pause / stop / power, intensity
  as volume (a global power scale: air and rotation fall off quadratically and
  cut out below 10 %), a progress bar, next/previous preset, and a built-in
  media library listing saved presets and wave/pulse/ramp/random/random-preset modes.
- **Patterns**: generated modes (wave, pulse, ramp, random walk, custom
  sequence, random preset), per-output switches («vibration in pattern»,
  «air in pattern»…), custom sequences as a text entity, and a preset library
  persisted across restarts.
- **Safety & automation**: `lovense_wevibe.vibrate_for` (vibrate N minutes, then
  auto-stop), «Connected» binary sensor for scenes («toy on → lights»),
  battery with last-known-value persistence for charge tracking.
- **Multi-device**: any number of toys and entries; HA picks the best scanner
  (proxy or adapter) per connection by RSSI.

## Supported devices

Lovense (36 models: Nora, Max, Edge, Lush, Hush, Domi, Diamo, Ridge, Gush,
Flexer and more) and WeVibe (16-bit, 8-bit and Chorus families) — the full
table with per-device outputs is in
[SUPPORTED_DEVICES.md](SUPPORTED_DEVICES.md).

## Requirements

- Home Assistant 2025.5+ (tested up to 2026.11).
- A supported Lovense / We-Vibe device (tested with Lovense Nora and Max 2).
- A Bluetooth radio visible to HA: built-in adapter or an **ESPHome Bluetooth
  Proxy** (recommended — toys work through proxies).
- For ESPHome proxies, **active scanning** is required so Lovense
  advertisements are received reliably:

```yaml
esp32_ble_tracker:
  scan_parameters:
    active: true
bluetooth_proxy:
  active: true
  cache_services: false
```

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
| `number` | Vibration, Rotation, Air level, Oscillation (per feature), Position / Position time (strokers), Pattern intensity / speed / smoothness |
| `media_player` | Pattern player (play/pause/stop/power, volume = power scale, media library) |
| `sensor` | Battery, Model, Firmware |
| `binary_sensor` | Connected |
| `switch` | Per-output pattern participation (vibration / rotation / air / oscillation) |
| `text` | Pattern sequence (e.g. `5,0,10,0`) |
| `button` | Save preset |

## Patterns and presets

1. Load a built-in pattern from the catalog (100 original patterns),
   type a sequence into the text entity, or import a community funscript:
   `tools/import_community_pattern.py --list` / `--catalog "Wave 01"` /
   `--url <funscript>` (see below).
2. **Save preset** stores it (auto-named, persisted in `.storage`).
3. The player plays it: media library, next/previous track, progress bar,
   pause freezes the position and silences the toy, resume continues.

## Services

- `lovense_wevibe.vibrate_pattern` — play a software pattern
  (`pattern: "5,0,10"`, `step_time: 0.5`).
- `lovense_wevibe.vibrate_for` — vibrate at `level` for `minutes`, then stop
  automatically (sleep-safety timer).

The standalone [tools/import_community_pattern.py](tools/import_community_pattern.py)
loads the built-in pattern pack (`--list`, `--catalog <name or number>`) and
imports Funscript/CSV by URL (`--url`).

## Performance

Idle load is negligible: one battery read per minute and one keep-alive
packet per 30 s of silence per device (~0.1–0.3 % of one core, mostly BLE
wait). The only user-controlled load is the pattern generator
(1–5 writes/s at the fastest speed). The heavy part of a proxy is its own
active scanning, not this integration.

## Privacy

To keep the activity log clean, exclude the integration from the logbook and
recorder in `configuration.yaml` (HA-level filtering, works reliably):

```yaml
logbook:
  exclude:
    entity_globs:
      - lovense_wevibe.*
recorder:
  exclude:
    entity_globs:
      - lovense_wevibe.*
```

Narrow it to specific entities (e.g. only the sliders) by listing
`entities:` instead of `entity_globs:`.

## Screenshots

**Controls** — sliders, per-output pattern toggles and the pattern player:

![Controls](images/controls.png)

**Sensors** — battery with charge history, model, firmware, the «Connected»
binary sensor:

![Sensors](images/sensors.png)

**Diagnostics** — resolved model and firmware version:

![Diagnostics](images/diagnostic.png)

## Localization

Configuration flow, options, services and entity names are localized:
English and Russian (`translations/`). The language follows the
user profile.

## Development

- Unit/integration tests: `python3 -m venv .venv && .venv/bin/pip install -r
  requirements-dev.txt && .venv/bin/python -m pytest tests/`
- Preflight against a real Home Assistant install:
  `python3 -m venv .venv-ha && .venv-ha/bin/pip install homeassistant==2026.11.2
  bleak habluetooth && .venv-ha/bin/python tools/preflight.py`
- `tools/validate_manifest.py` — manifest schema check.
- See [CONTRIBUTING.md](CONTRIBUTING.md) for architecture details.

## License & attribution

BSD 3-Clause. Protocol knowledge and device tables are derived from
[Buttplug](https://buttplug.io) (Nonpolynomial Labs LLC, BSD 3-Clause) — see
[LICENSE](LICENSE).

## Releasing via HACS

1. Bump `version` in `custom_components/lovense_wevibe/manifest.json`.
2. Update [CHANGELOG.md](CHANGELOG.md).
3. Tag the commit and publish a GitHub release — the
   [release workflow](.github/workflows/release.yml) builds and attaches the
   zip automatically (`zip_release: true`, `filename` in [hacs.json](hacs.json)).
