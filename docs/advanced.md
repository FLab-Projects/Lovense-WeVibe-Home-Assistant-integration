# Advanced guide

> 📖 [Русская версия](advanced.ru.md) · [Back to the README](../README.md)

Everything the [README](../README.md) leaves out: all actions, pattern
formats, how patterns fit a toy, music internals, the Buttplug server,
Bluetooth details and performance.

- [Entities](#entities)
- [Actions](#actions)
- [Patterns in depth](#patterns-in-depth)
- [How a pattern fits a toy](#how-a-pattern-fits-a-toy)
- [Music in depth](#music-in-depth)
- [Buttplug server (games, video sync)](#buttplug-server-games-video-sync)
- [Bluetooth and ESPHome proxies](#bluetooth-and-esphome-proxies)
- [Performance](#performance)
- [Privacy checklist](#privacy-checklist)
- [Diagnostics](#diagnostics)

## Entities

Every toy is a device with these entities (only those its model has):

| Platform | Entities |
|---|---|
| `number` | Vibration, Rotation, Air level, Oscillation (one per output), Position and Position move time (strokers), Pattern strength / speed / smoothness, Music delay, Start level; Vibration / Rotation / Air / Oscillation power — how strongly each motion plays patterns (toys with several kinds of outputs) |
| `select` | Pattern — choosing one plays it; Light colour (Gemini: red, green, blue); Turbo duration (Spinel: 15–60 s) |
| `media_player` | Patterns — patterns and music: play/pause/stop, volume = overall power, next/previous, shuffle, repeat, media browser |
| `button` | Stop, Power off (switches the toy off completely, like holding its button: it leaves Bluetooth and only its own button turns it back on), Save pattern |
| `sensor` | Battery (keeps the last value while the toy is off) |
| `binary_sensor` | Connected |
| `switch` | Adapt patterns; «… in patterns» per output type (toys with several kinds of outputs); Indicator light (Lovense), Light ring (Domi) — the toy remembers these itself; Heating and Turbo (Spinel; *Stop all* switches both off; turbo ends by itself) |
| `text` | Pattern sequence (e.g. `5,0,10,0`) |

Output sliders always start at 0 and return to 0 when the toy disconnects.
Model code and firmware are on the device page. Entity IDs follow the
device name and your language — look them up on the device page.

## Actions

Toy actions target devices (`device_id`, one or several):

| Action | What it does |
|---|---|
| `lovense_wevibe.play_pattern` | Play a library pattern (name or id), a share code, a Lovense pattern or `5,10,0`. Optional `intensity`, `tempo`, `minutes` (automatic stop), `loop: false` (play once), `fade_in` (minutes to rise from a whisper to the intensity) |
| `lovense_wevibe.vibrate_for` | Vibrate at `level` (0–20) for `minutes`, then stop |
| `lovense_wevibe.stop` | Stop every output, pattern and music |
| `lovense_wevibe.sleep_timer` | Stop everything in `minutes`, fading patterns and music out (0 cancels); the player shows it as the `sleep_timer_ends` attribute |
| `lovense_wevibe.probe_motion` | Experimental, Lovense only: listen to the toy's motion sensor for `seconds` and return what it sent (see [motion sensors](#motion-sensors-experimental)) |
| `lovense_wevibe.follow` | Let an entity drive the toy live: `entity_id`, optional `attribute`, `min` / `max` (default: the entity's own min/max, else 0–100), `output` (vibrate, rotate, constrict, oscillate), `minutes` |

Emergency stop, no target: `lovense_wevibe.stop_all` stops every toy,
pattern, song, group and follow mode, and disconnects Buttplug clients.

Library actions:

| Action | What it does |
|---|---|
| `lovense_wevibe.import_pattern` | Import from `url` or `content`; returns the new pattern's id and name |
| `lovense_wevibe.export_pattern` | Export as `share_code`, `json`, `funscript` or `lovense`; returns the content |
| `lovense_wevibe.delete_pattern` | Remove one of your patterns |

Standard media player actions work too: `media_player.play_media` with a
pattern id or name, an audio URL or a media source (music), `media_pause`,
`media_stop`, `volume_set`, `shuffle_set`, `repeat_set`, `join`, `unjoin`.

### Groups

`media_player.join` on one toy's *Patterns* player makes the others its
members. The leader's engine — pattern, music, follow, even Pattern Studio
recording — drives every member at the same tick, each through its own
channel plan, range, intensity and maximum level (tempo and position are the
leader's). Commands on a member's player (play, pause, stop, next, play
media) control the group. A direct command to a member — an action such as
`play_pattern` or `vibrate_for` targeting that device — takes it out of the
group first. A member that disconnects is skipped and rejoins the beat when
it is back.

### Follow mode

`follow` subscribes to the entity's state changes and maps the value from
`min`..`max` to 0..1 on `output`; with *Adapt patterns* on, the toy's other
outputs follow it as for a single-track pattern. Unknown, unavailable or
non-numeric states switch the toy off until a number arrives. Pause holds
it at zero, play resumes at the current value. A pattern, music or a stop
ends it.

```yaml
action: lovense_wevibe.play_pattern
data:
  device_id: 0123456789abcdef0123456789abcdef
  pattern: generated:wave  # an id, or a name in your language
  intensity: 60
  minutes: 20
```

## Patterns in depth

One library serves every toy, in three folders: **My patterns** (stored in
`.storage`), **Generated** (wave, pulse, ramp, random — new every cycle) and
the **Pattern pack** (100 sessions of 8–20 minutes). Built-in names follow
the Home Assistant server language.

The pack is not a file: `pattern_pack.py` composes each session from a
recipe (a character and a number) the first time it plays, the same every
time. Ten characters — wave, pulse, heartbeat, tease, edge, climb, ocean,
storm, spiral, drift — shape the arc: warm-up, build, peaks, lulls. Every
session writes all the tracks — three motors, rotation that changes
direction, air, thrusting — each with a rhythm of its own, so they never
move in lockstep. A toy plays what it has and adapts or skips the rest
([adaptation](#how-a-pattern-fits-a-toy)). Sessions loop seamlessly.

Playback modifiers: **intensity** (gain), **tempo** (playback speed, 25–400 %)
and **smoothness** (eases jumps); the toy's maximum level always applies on
top. Repeat: *one* loops the pattern, *all* goes through the folder, *off*
plays once.

### Import formats

Detected automatically — in Pattern Studio, the device's *Configure →
Import a pattern*, or `import_pattern`:

| Format | Notes |
|---|---|
| Funscript (`.funscript`) | intensity from stroke **speed** (vibrators) or **position** (strokers, pumps); `*.twist.funscript` becomes rotation |
| Lovense Pattern | `V:1;F:v,r;S:100#20;10;5` (one string, or JSON with `rule` / `strength`) |
| Lovense PatternV2 | JSON with `actions: [{ts, pos}]` |
| CSV | `time_ms,value` rows or one value per row (0–1, 0–20 or 0–100) |
| Sequence | `5,10,0` — levels 0–20, 0.5 s per step at 100 % tempo |
| Share code | `LWP1:…` from Pattern Studio or `export_pattern`, or the integration's JSON |

### Pattern format v2

```json
{
  "format": "lovense_wevibe.pattern", "version": 2,
  "name": "Slow tease", "loop": true,
  "tracks": {
    "vibrate": [[0, 0.0], [800, 0.6, "ease"], [1500, 1.0]],
    "rotate":  [[0, 0.0], [3000, -0.5]]
  }
}
```

Tracks are output kinds — `vibrate`, `rotate` (−1…1, sign = direction),
`constrict`, `oscillate` — or one motor, e.g. `vibrate:1`. Keyframes are
`[time_ms, value, interpolation]` with `step`, `linear` (default) or
`ease`. Up to 2 hours and 20 000 keyframes. A share code is the same JSON,
zlib-compressed and base64url-encoded after `LWP1:`. Source:
[pattern_model.py](../custom_components/lovense_wevibe/pattern_model.py).

### Motion sensors (experimental)

Lovense's own app can let one toy drive another — move a Max and a Nora
answers. The protocol documented by the Buttplug project describes a motion
stream for Max and Nora: after `StartMove:1;` the toy sends accelerometer
readings (`G` and three 16-bit numbers) until `StopMove:1;`. Which toys and
firmwares really do that is not known yet — `probe_motion` finds out: run
it in *Developer tools → Actions*, move the toy, and look at
`motion_readings`. Reports with the model are welcome in the issues.

## How strong is strong

Every level on its way to the toy is multiplied: the pattern's value ×
**Pattern strength** × **Overall power** (the player's volume), on the range
left by the maximum level. Two things decide how that feels:

- **Feeling has a threshold.** Perceived strength grows roughly with the
  stimulus itself (Stevens' power law: for vibration the exponent is close to
  1, unlike brightness, where it is about 0.33), but only above a detection
  threshold — and toy motors do not even start below a minimum level. A
  plain product of small numbers lands below that threshold: a quiet pattern
  at half volume used to be "off".
- **So outputs start at a floor.** Zero stays zero; any other value is
  mapped to `start + (1 − start) × value` of the range. *Start level*
  (device configuration, 0–50 %, default 15 %) sets that floor: raise it if
  low settings feel like nothing, lower it for finer control at the bottom.
  It applies to everything — sliders, patterns, music, games.

The **maximum level** (0–20, *Configure* on the device) is a share of each
output's own range: 10 means half of the vibration's 0–20, of a We-Vibe's
0–15 and of the Max's air pump (0–3), never less than one step.

The **air pump** (Lovense Max) inflates and deflates over seconds, so its
level changes at most every 1.5 s — the latest value wins, switching off
goes out at once. Other outputs are not held back. Pattern Studio draws a
dashed staircase on such coarse lanes: the steps the chosen toy really
plays.

## How a pattern fits a toy

Patterns describe tracks, not toys, so every toy plays every pattern.
For each pattern and toy the integration decides once where every output
takes its value from ([channels.py](../custom_components/lovense_wevibe/channels.py)):

1. **Direct** — the output's own track: `vibrate:1`, then `vibrate` (which
   drives every vibrator).
2. **Adapted** — a track the toy has no output for moves to a free output of
   another kind: a Nora pattern's rotation drives a Max's air pump, a Max
   pattern's air turns a Nora's head, a second motor's track becomes a
   rotation. Preference per output:

   | Output | Takes spare tracks in this order |
   |---|---|
   | vibration | vibration, oscillation, air, rotation |
   | oscillation | oscillation, vibration, air, rotation |
   | rotation | rotation, oscillation, air, vibration |
   | air | air, oscillation, rotation, vibration |

3. **Derived** — outputs still without a track follow the main one
   (vibration, then oscillation, air, rotation), so a plain vibration pattern
   moves the whole toy.

Values are converted on the way: rotation feeds other outputs as its
magnitude, and the air pump — slow by nature — gets a two-second average of
any other kind of track. Pattern Studio shows the result for the chosen toy.

The **Adapt patterns** switch (per toy) turns steps 2 and 3 off: tracks play
only on their own outputs, the rest stay still. **«… in patterns»** switches
take one output kind out entirely.

## Music in depth

`media_player.play_media` with an `http(s)` URL or a media source starts
music mode ([music.py](../custom_components/lovense_wevibe/music.py)):

1. Home Assistant's ffmpeg decodes the stream to 8 kHz mono and splits it
   with filters into **bass** (< 180 Hz), **mids** (250 Hz – 2 kHz) and
   **highs** (> 2.5 kHz).
2. Every 100 ms each band's level is measured against its own recent peak
   (automatic gain, halving in about 7 s), with an expanding curve so music
   that is loud all the time still has contrast. Silence is a gate.
3. A **beat** is the bass jumping well above its one-second average (at most
   about three per second).
4. Tracks: `vibrate` = 0.7 × bass + 0.3 × mids + beat kick; `vibrate:1` =
   highs; `rotate` = mids, direction flips every 16 beats; `oscillate` =
   bass with beat pulses; `constrict` = loudness over ~2 s. They go through
   the same channel plan as patterns.
5. Values are applied after **Music delay** (0–5 s), so the toy lines up with
   speakers that buffer audio.

Reading is paced in real time; *pause* stops reading (the stream waits),
*stop*, a pattern or the end of the stream switch the toy off. Only
`http(s)` URLs are accepted, so ffmpeg never opens local files or devices.
Load: about 1 % of a desktop CPU core, a few percent of a Raspberry Pi 4.

**Music Assistant** uses its *Home Assistant media players* provider, which
calls `play_media` with an MP3 "flow" stream. MA cannot sync players of
different kinds, hence the delay setting; a *Universal group* plays the same
queue on the toy and your speakers.

## Buttplug server (games, video sync)

Buttplug clients — games with Buttplug support, script players — can
control the toys connected to Home Assistant, like Intiface Central:

1. *Settings → Devices & Services → Add Integration → Lovense & WeVibe →
   Enable the Buttplug server*.
2. Point the client at `ws://<home-assistant-ip>:12345`.

The server listens on **its own port**, never on Home Assistant's, so it is
not reachable through Home Assistant Cloud or a reverse proxy. By default it
accepts local-network clients only; the options can also require a secret
token in the URL (the full URL is shown there). Every value obeys the toy's
maximum level, and everything a client started stops when it disconnects.
Buttplug itself has no authentication — keep it on a trusted network.

## Bluetooth and ESPHome proxies

- A toy connects through the adapter or proxy that hears it best **and** has
  a free connection slot; with several proxies this works with no setup.
- A BLE connection cannot roam: carry the toy to another room and the link
  stays on the first proxy until it drops, then reconnects through the
  nearest one, usually within seconds.
- A switched-off toy costs nothing: the integration only tries to connect
  while the toy is advertising, and picks it up within a couple of seconds
  of it being switched on again.
- Each connected toy keeps **one connection slot** busy. ESPHome proxies have
  3 by default (`connection_slots` raises it); when every proxy near the toy
  is full, a repair issue says so.
- ESP32 boards share one radio between Wi-Fi and Bluetooth; an Ethernet
  proxy (e.g. Olimex ESP32-POE) is the most robust choice.
- Proxies need **active** mode; active scanning helps Lovense advertisements
  arrive reliably:

```yaml
esp32_ble_tracker:
  scan_parameters:
    active: true
bluetooth_proxy:
  active: true
```

## Performance

Idle load is negligible: one battery read per minute per connected toy,
which doubles as the keep-alive. Output changes are coalesced — a burst of
values (a fast slider, a game sending 60 updates per second) goes out at most
20 times per second, the latest value wins, so a proxy queue never builds
up. Patterns send only changed levels. The heavy part of a proxy is its own
active scanning, not this integration.

## Privacy checklist

- Keep the toys out of history and the logbook:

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

  Adjust the globs if you renamed the devices.
- *Settings → Voice assistants → Expose*: make sure the toys are not exposed.
- Keep the toys out of areas and groups that broad automations target
  (e.g. "pause every media player").
- Pattern Studio is in every user's sidebar; each user can hide it for
  themselves (Profile → *Change the order and hide items from the sidebar*).
  What each user may do:
  - **administrators** — everything, including the PIN, importing from a
    link (`import_pattern` with a `url`) and the toys' configuration;
  - **regular users** — drive the toys (Remote, patterns, Together,
    recording, the integration's actions, writing and removing programs on
    the toy) and keep the shared library (save, rename, delete, import a
    file or a code);
  - **read-only users** — look, and stop: they cannot drive a toy or change
    the library, but *Stop all* and every stop always work.

  Pattern Studio's commands and the integration's own actions check this
  per toy (the right to control one of its entities), like Home Assistant
  does for entity actions.
- Music Assistant shows its players to everyone who uses it — add only the
  toys you want there.
- Nothing leaves your network: no cloud, no account, no telemetry.

## Diagnostics

*Device page → ⋮ → Download diagnostics* gives the model code, firmware,
which proxy the toy uses, signal strength, the last error and recent
Bluetooth traffic (addresses redacted). When the toy is connected it also
holds the toy's raw answers to a few read-only questions (`replies`: model,
capabilities, programs stored on the toy, lights) — what we need to support
a new model or feature. Attach it to bug reports. For more detail:

```yaml
logger:
  logs:
    custom_components.lovense_wevibe: debug
```
