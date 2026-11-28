# Contributing

> 📖 [Русская версия](CONTRIBUTING.ru.md)

Thanks for helping! You do not need to write code to make a difference:

| You can… | How |
|---|---|
| **Confirm your toy works** | Open an issue "Model X works ✅" — it gets a ✅ in [SUPPORTED_DEVICES.md](SUPPORTED_DEVICES.md) |
| **Report a missing toy** | [New device issue](https://github.com/FLab-Projects/Lovense-WeVibe-Home-Assistant-integration/issues/new?template=new_device.yml) with diagnostics |
| **Add your toy yourself** | [Add your toy](#add-your-toy) — usually one entry |
| **Translate** | [Translations](#translations) — two files |
| **Fix or build something** | [Development](#development) |

- [Add your toy](#add-your-toy)
- [Translations](#translations)
- [Development](#development)
- [Architecture](#architecture)
- [Add a brand](#add-a-brand)
- [Releasing](#releasing)

## Add your toy

Device tables come from the open [Buttplug](https://buttplug.io) project and
are generated into `device_configs.py` — never edit that file. Your toy goes
into [`device_overrides.py`](custom_components/lovense_wevibe/device_overrides.py),
which is merged on top.

### 1. Find the model code

- **Lovense**: switch the toy on and let Home Assistant connect. An unknown
  model logs a warning: *"… reports the unknown model code 'XY' (firmware 3)"*.
  The code is also in the device's diagnostics (`gatt_history`, the reply to
  `DeviceType;`, which looks like `XY:3:0082059AD3BD;`).
- **We-Vibe**: the code is the toy's Bluetooth name (as shown in *Settings →
  Devices & Services → Bluetooth → Advertisement monitor*, or any BLE scanner
  app such as nRF Connect).

### 2. Describe what it can do

Outputs, in the order the toy addresses them:

| Output | Range | What |
|---|---|---|
| `vibrate` | `[0, 20]` Lovense, `[0, 15]` We-Vibe | a vibration motor; several → index 0, 1, … |
| `rotate` | `[-20, 20]` | rotation, sign = direction |
| `constrict` | `[0, 3]` | air pump (Lovense Max) |
| `oscillate` | `[0, 20]` | thrusting / oscillation |

For Lovense the protocol is picked from the outputs exactly as Buttplug
does: one output, vibrate + constrict (Max-like), vibrate + rotate
(Nora-like), several vibrators (`Mply`). If your toy is like an existing
model, copy that model's outputs from
[SUPPORTED_DEVICES.md](SUPPORTED_DEVICES.md) / `device_configs.py`.

### 3. Add the entry

```python
# custom_components/lovense_wevibe/device_overrides.py
EXTRA_DEVICES = {
    "lovense": {
        "XY": {
            "name": "Lovense Example",
            "outputs": [
                {"type": "vibrate", "index": 0, "range": [0, 20]},
                {"type": "rotate", "index": 1, "range": [-20, 20]},
            ],
            "inputs": [{"type": "battery", "index": 2, "range": [0, 100]}],
        },
    },
}
```

**We-Vibe** keys are Bluetooth names, which also makes the toy discoverable:
use the brand family that matches its protocol (`wevibe`, `wevibe-8bit`,
`wevibe-chorus`) and add a matcher to `manifest.json`:
`{"local_name": "Glow"}`. Names too generic to trust (like "Sync") belong in
`GENERIC_WEVIBE_NAMES` in `catalog.py` instead — those toys are added by hand.

### 4. Check and send

```bash
python3 tools/generate_supported_devices.py   # refreshes SUPPORTED_DEVICES.md
pytest tests/test_guardrails.py tests/test_protocols.py
```

The guard-rail tests check every model automatically: well-formed outputs,
unique indexes, and that any value encodes to a valid command. Tested it on
the real toy? Add its name to `TESTED` in
`tools/generate_supported_devices.py`. Then open a pull request.

It also helps everyone if you send the model to
[Buttplug](https://github.com/buttplugio/buttplug)
(`crates/buttplug_server_device_config/device-config/protocols/`); once it
lands there, the override can go.

## Translations

1. Copy `custom_components/lovense_wevibe/translations/en.json` to
   `<language>.json` (e.g. `de.json`) and translate the values. Keep
   `{placeholders}` as they are — a test checks every key and placeholder.
2. Pattern Studio: add a block for your language to `STRINGS` in
   `custom_components/lovense_wevibe/frontend/studio-strings.js` (missing keys
   fall back to English).
3. Built-in pattern names live in the `selector` section of the same JSON.

## Development

```bash
python3.14 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
ruff check . && ruff format --check . && pytest
```

- Tests run against a real Home Assistant with a simulated Bluetooth radio
  (`FakeRadio`, `FakeClient` in `tests/conftest.py`) — no hardware needed.
  The music end-to-end test needs `ffmpeg` on the PATH and is skipped
  otherwise.
- Pattern Studio is plain JavaScript modules — no build step. Edit
  `frontend/*.js`, reload the browser (the URL carries a content hash, so
  caches refresh by themselves). `node --check frontend/*.js` catches syntax
  errors.
- To try changes in a real Home Assistant, copy
  `custom_components/lovense_wevibe` into its `config/custom_components/` and
  restart.
- CI runs ruff, the tests, hassfest and the HACS validation on every push.

## Architecture

```
custom_components/lovense_wevibe/
├── lovense/, wevibe/   brand protocols: pure logic, no HA imports (ported from Buttplug)
├── protocols.py        shared ButtplugProtocol interface and Request (command + reply check)
├── device_configs.py   model tables, generated from Buttplug — do not edit
├── device_overrides.py models added or fixed by this project
├── catalog.py          brand detection from advertisements, model definitions, protocol factory
├── connection.py       one GATT session: characteristics, notifications, writes, requests
├── toy.py              a toy's life cycle: connections, identification, outputs
├── pattern_model.py    pattern format v2: keyframe tracks (pure logic)
├── pattern_codec.py    import/export: funscript, Lovense, CSV, share codes; generators
├── library.py          the shared pattern library (.storage + built-in + pack)
├── pattern_pack.py     the pattern pack: 100 recipes composed into sessions on first play
│                       (after changing it: python tools/generate_pack_previews.py)
├── channels.py         pattern tracks → toy outputs (adaptation, pure logic)
├── music.py            music: ffmpeg → bass/mids/highs → tracks (the analyser is pure logic)
├── studio_lock.py      the studio's PIN (salted hash in .storage)
├── user_data.py        favourites and playlists per Home Assistant user
├── pattern_player.py   playback: 100 ms tick, intensity/tempo/smoothness, queue, live, music, follow, groups
├── websocket.py        WebSocket commands for the library and Pattern Studio
├── panel.py            registers the Pattern Studio panel and serves frontend/
├── frontend/           the panel, plain web components (no build):
│   ├── pattern-studio.js   panel shell: toy, status, modes; the editor (one chart), preview, import, sharing
│   ├── studio-control.js   Simple and Patterns modes (driven by the toy's entities)
│   ├── studio-select.js    dropdowns in the studio's style (no native <select>)
│   ├── studio-lock.js      the PIN lock screen (studio_lock.py keeps the PIN)
│   ├── studio-picker.js    Create mode's start page: tiles and the library as cards
│   ├── studio-theme.js     colours, haptics, calm mode (per browser); thumbnails
│   ├── lovense-toy-card.js the dashboard card (reuses studio-control.js)
│   ├── studio-model.js     pattern math (mirrors pattern_model.py in the browser)
│   ├── studio-strings.js   RU/EN strings
│   ├── studio-dialogs.js   in-panel dialogs instead of confirm/alert
│   ├── studio-recorder.js  real-time recording, one column per channel
│   └── studio-audio.js     audio → pattern (loaded on demand)
├── server.py           Buttplug v4 server (own port, optional)
└── platform files      entities — windows onto Toy and PatternPlayer state
blueprints/automation/lovense_wevibe/   ready-made automations (tested in tests/test_blueprints.py)
images/logo.svg                         logo source; tools/generate_icons.py renders brand/
```

Core rules:

- **An entry is created without the toy.** The model is detected once while
  adding the toy and stored in the entry; if the toy later reports another
  model, the entry is updated and reloaded.
- **Everything tied to a connection is a session task**
  (`_start_session_task`) and is cancelled when the link drops. After a drop
  the outputs count as off, and nothing resumes on its own.
- **Outputs go through a scheduler**: `async_set_level` (sliders, actions)
  and `async_apply_output` (patterns, Buttplug) store values, and writes go
  out at most every `MIN_WRITE_INTERVAL`, the latest value wins.
- **Requests with replies** (`Request`) are serialised separately from
  writes and accept only a reply of the expected shape.
- **Patterns know nothing about toys.** Values 0–1 are scaled to a toy's
  range and limit only in the player, after `channels.py` has mapped tracks
  to outputs. A new import format is a function in `pattern_codec.py` that
  returns a `Pattern`, plus a branch in `parse()`.

## Add a brand

1. Study the Rust implementation in
   [Buttplug](https://github.com/buttplugio/buttplug):
   `crates/buttplug_server/src/device/protocol_impl/<brand>.rs` and
   `device-config/protocols/<brand>.yml`.
2. Create `custom_components/lovense_wevibe/<brand>/__init__.py` — a
   `ButtplugProtocol` subclass: `service_candidates()`, `set_output()`,
   `stop_all()` and the hooks you need (`identify_request()`,
   `battery_request()`, `keepalive_request()`, `power_off_command()`,
   `initialize_commands()`, `write_ack_mode`).
3. Add the brand to `SUPPORTED_BRANDS` in `tools/extract_device_configs.py`
   and regenerate `device_configs.py` (it reads a Buttplug checkout).
4. Register the protocol and manufacturer in `catalog.py`, teach
   `detect_brand()` the brand, and add matchers to `manifest.json`. Only
   distinctive ones: generic UUIDs (0xFFF0, Nordic UART) and generic names are
   rejected by `test_manifest_matchers_match_catalog`.
5. Tests: protocol unit tests and a toy profile in `tests/conftest.py`
   (`ToyProfile` with the brand's GATT services).

The connection layer does not do yet what some brands (e.g. Satisfyer) need:
reading GATT characteristics to identify, writing to several characteristics,
repeating the last packet as a keep-alive, identifying by manufacturer data.

## Releasing

1. Update [CHANGELOG.md](CHANGELOG.md).
2. Publish a GitHub release tagged `vX.Y.Z` — the
   [release workflow](.github/workflows/release.yml) stamps the version into
   the manifest, builds `lovense_wevibe.zip` and attaches it
   (`zip_release: true`, `filename` in [hacs.json](hacs.json)).
