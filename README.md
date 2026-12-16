<p align="center">
  <img src="custom_components/lovense_wevibe/brand/icon@2x.png" alt="Lovense & We-Vibe for Home Assistant" width="120">
</p>

<h1 align="center">Lovense & We-Vibe for Home Assistant</h1>

<p align="center">
  <b>Your toys in your smart home — local, private, no app and no cloud.</b><br>
  Bluetooth sex toy control with patterns, a pattern studio, music sync and automations.
</p>

<p align="center">
  <a href="https://github.com/FLab-Projects/Lovense-WeVibe-Home-Assistant-integration/releases"><img alt="Release" src="https://img.shields.io/github/v/release/FLab-Projects/Lovense-WeVibe-Home-Assistant-integration?style=flat-square"></a>
  <a href="https://hacs.xyz"><img alt="HACS custom repository" src="https://img.shields.io/badge/HACS-custom-41BDF5?style=flat-square"></a>
  <img alt="Home Assistant 2026.10+" src="https://img.shields.io/badge/Home%20Assistant-2026.10%2B-18BCF2?style=flat-square">
  <a href="https://github.com/FLab-Projects/Lovense-WeVibe-Home-Assistant-integration/actions/workflows/tests.yml"><img alt="Tests" src="https://img.shields.io/github/actions/workflow/status/FLab-Projects/Lovense-WeVibe-Home-Assistant-integration/tests.yml?style=flat-square&label=tests"></a>
  <a href="LICENSE"><img alt="License: BSD-3-Clause" src="https://img.shields.io/badge/license-BSD--3--Clause-blue?style=flat-square"></a>
</p>

<p align="center">
  English · <a href="README.ru.md">Русский</a> · <a href="SUPPORTED_DEVICES.md">Supported devices</a> · <a href="docs/advanced.md">Advanced guide</a>
</p>

> 🔞 **Adults only.** This project is about sex toys. It is not affiliated
> with or endorsed by Lovense (Hytto Ltd.) or We-Vibe (WOW Tech Group) and
> controls devices you own.

Lovense and We-Vibe toys talk Bluetooth Low Energy — the same radio Home
Assistant already uses for thermometers and plant sensors. This integration
connects to them directly, through your Home Assistant's Bluetooth adapter
or an **ESPHome Bluetooth proxy** anywhere in the house, so a toy becomes a
regular device: sliders, a media player, a battery sensor, automations.
No Lovense Remote app, no account, nothing leaves your network.

## ✨ What it can do

- 🔍 **Finds toys by itself** — switch a toy on and Home Assistant offers to
  add it; model and firmware are detected automatically.
- 🎚️ **Direct control** — vibration, rotation, air (constriction), thrusting
  and stroker position, each with its own slider.
- 📚 **A pattern library for every toy** — 4 generated patterns, a pack of
  100 sessions of 8–20 minutes that use every motion a toy has, and your
  own. One pattern plays on any toy.
- 🎨 **Pattern Studio** — a sidebar panel in four modes: simple sliders, a
  player with the library, every toy together, and an editor to draw and
  record patterns, with live preview on the toy. Light and dark, made for
  phones too, full screen.
- 🔗 **Share patterns as text** — a pattern fits into one short code you can
  send in any messenger; paste it and it opens. No cloud, no account.
- 🎵 **Music** — the toy plays along with any audio: Music Assistant,
  internet radio, your own files. Bass, beats and melody drive different
  motions.
- 🧩 **Patterns fit your toy** — a pattern made for a rotating Nora also
  plays on an air-pumping Max or a simple Lush, using whatever the toy has.
- 📥 **Import from anywhere** — funscript, Lovense patterns, CSV, share
  codes; export and share yours.
- 🤖 **Automations and blueprints** — start, stop and time anything; eight
  ready-made blueprints import in one click: a wake-up alarm, a low-battery
  reminder, voice commands and more.
- 🎙️ **Voice commands** — "vibration 40 percent", "stronger", "stop the
  toy in 20 minutes" through Assist, fully local if your voice pipeline is.
- ⏱️ **Sleep timer and PIN lock** — everything fades out at the time you
  choose; a PIN keeps the studio closed on a shared tablet.
- 💞 **Play together** — one orb or one pattern for every toy at once, each
  person with their own power and start level; or group toys like speakers.
- 📈 **Follow anything** — a heart-rate sensor, a slider or a lamp's
  brightness can drive a toy live.
- 🛑 **Emergency stop** — one action, button or blueprint stops every toy,
  pattern, song and game at once.
- 🎮 **Games and video sync** — an optional Buttplug server, so apps made
  for Intiface can use toys connected to Home Assistant.
- 🛡️ **Safety built in** — a maximum level per toy that every control obeys,
  automatic stop timers, nothing resumes on its own after a reconnect.
- 📡 **Whole-house range** — any number of toys and Bluetooth proxies;
  Home Assistant picks the best path automatically.
- 🌍 **English and Russian**, following the Home Assistant theme.

<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="images/studio-player-en-dark.webp"><img src="images/studio-player-en.webp" alt="Pattern Studio, Patterns mode: the player with the library" width="900"></picture>
</p>

## 🚀 Quick start

**You need**

- Home Assistant **2026.10** or newer.
- Bluetooth that Home Assistant can use: a built-in adapter, a USB dongle, or
  (best) an [ESPHome Bluetooth proxy](https://esphome.io/components/bluetooth_proxy.html)
  near where the toy is used. The proxy must allow connections
  (`bluetooth_proxy: active: true`).
- A [supported toy](SUPPORTED_DEVICES.md) — 59 Lovense and We-Vibe models.

**Install**

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=FLab-Projects&repository=Lovense-WeVibe-Home-Assistant-integration&category=integration)

1. Open HACS (on Home Assistant 2026.11+: *Settings → Marketplace*), add
   this repository as a custom repository of type **Integration** — or use
   the button above.
2. Install **Lovense & WeVibe** and restart Home Assistant.

<details>
<summary>Manual installation</summary>

Download `lovense_wevibe.zip` from the
[latest release](https://github.com/FLab-Projects/Lovense-WeVibe-Home-Assistant-integration/releases/latest),
unpack it into `config/custom_components/lovense_wevibe/` and restart Home
Assistant.

</details>

**Add a toy**

1. Close the Lovense Remote / We-Vibe app on your phone — a toy talks to one
   app at a time.
2. Switch the toy on. Within a minute *Settings → Devices & Services* shows
   it as **Discovered** — click *Add*.
3. That's it. The toy's device page has everything; the **Pattern Studio**
   appears in the sidebar.

[![Add the integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=lovense_wevibe)

The toy can stay switched off: its entities wait and come alive the moment it
is turned on again.

### What you get

Every toy is a regular Home Assistant device. **Controls**: a slider per
motion, the pattern picker and player with strength, speed and smoothness,
stop and power-off buttons. **Configuration**: pattern adaptation, which
outputs take part, music delay and the start level. Plus the **battery** and
the **connection** state:

<table>
  <tr>
    <td valign="top" width="50%"><img src="images/device-controls.png" alt="Controls: air level, pattern, pattern strength, pattern sequence, pattern smoothness, pattern speed, player, power off, save pattern, stop, vibration" width="100%"></td>
    <td valign="top" width="50%">
      <img src="images/device-configuration.png" alt="Configuration: adapt patterns, air in patterns, music delay, start level, vibration in patterns" width="100%"><br>
      <img src="images/device-sensors.png" alt="Sensors: battery" width="100%"><br>
      <img src="images/device-diagnostic.png" alt="Diagnostic: connection" width="100%">
    </td>
  </tr>
</table>

## 🎛️ Everyday use

### On a dashboard

The integration brings its own card — the studio's **Remote** or
**Patterns** screen for one toy, with its connection, battery and a stop
button. Add it from the card picker (*Lovense & WeVibe toy*) or in YAML:

```yaml
type: custom:lovense-toy-card
device_id: YOUR_TOY_DEVICE_ID   # optional: the first toy otherwise
mode: simple                    # or: patterns
```

<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="images/card-en-dark.webp"><img src="images/card-en.webp" alt="The toy card in Remote and Patterns mode" width="760"></picture>
</p>

Prefer the standard cards? Every toy has a media player called
**Patterns**, a **Pattern** picker, sliders and a battery sensor (entity IDs
follow your toy's name and language — pick them in the card editor):

```yaml
type: vertical-stack
cards:
  - type: media-control
    entity: media_player.lovense_nora_patterns
  - type: entities
    entities:
      - select.lovense_nora_pattern
      - number.lovense_nora_pattern_strength
      - number.lovense_nora_pattern_speed
      - number.lovense_nora_vibration
      - number.lovense_nora_rotation
      - sensor.lovense_nora_battery
      - button.lovense_nora_stop
```

The media player does what you expect: play, pause, next/previous pattern,
shuffle, repeat, and **volume = overall power**.

### Patterns

Pick a pattern in the **Pattern** list, the media player's *Browse media* or
with the `lovense_wevibe.play_pattern` action. Three sliders shape it while
it plays:

- **Pattern strength** — how strongly patterns play;
- **Pattern speed** — how fast (25–400 %);
- **Pattern smoothness** — softens sudden jumps.

Low settings never fade into nothing: every output starts at a **start
level** (device configuration, 15 % by default) — raise it if gentle
settings feel like nothing. Why and how:
[how strong is strong](docs/advanced.md#how-strong-is-strong).

Your own patterns come from Pattern Studio, an import, or simply typing
levels into **Pattern sequence** (`5,10,15,10`) and pressing **Save pattern**.

### Pattern Studio

A panel in the sidebar, open to every user (read-only users can look and
stop; [who may do what](docs/advanced.md#privacy-checklist)). Pick the toy at the top — next
to it are its connection and battery, a full-screen button, the power button
and the red **Stop all**. The power button asks first and then switches the
toy off completely, like holding its own button: it leaves Bluetooth and
only that button turns it back on (the integration picks it up by itself).
The dashboard card has the same button. The controls adapt to the toy: a Nora gets vibration and
rotation, a Max vibration and air, a Lapis three motors. Four modes:

**Remote** — one card per channel: a slider for its power, a switch to turn
it on and off, and *Off / Soft / Medium / Strong* for all at once. The orb
breathes with the strongest channel — and it is made of jelly: drag it up
or down to set every channel at once, tap it and it wobbles. Below,
**Lights**: the toy's indicator (the Domi's light ring, the Gemini's
colour), as in the Lovense app; the toy remembers it itself. A Spinel also
gets **Heating** and **Turbo** (15–60 s, ends by itself) — *Stop all*
switches both off.

**Patterns** — the player: what is playing with its curve and progress,
previous / play-pause / next, shuffle and repeat; the ✕ clears it. Beside
it, the library in tabs:

- **Favourites** — every pattern with a ♥, yours alone (each Home Assistant
  user has their own). *Play all* plays them in turn.
- **Playlists** — your own lists: make one, add patterns with the list-plus
  button on any row, play it; next / previous follow the playlist.
- **All** — the whole library with thumbnails, search and folders.
- **On the toy** — for toys that keep patterns themselves (Gemini, Edge…):
  the programs its own button plays, even with no Home Assistant around.
  Keep a copy in *Mine* or remove one from the toy.

The ⋯ on any pattern: add to a playlist, open in the editor, **write to the
toy** (when it keeps programs), and for your own patterns rename or delete.
Any pattern can go to the toy; it keeps one channel (the strongest
vibration) with 10 strength steps, 10 a second, up to a minute. Writing
takes about as long as the pattern plays — the window can be hidden, it
carries on.

Below: **Pattern strength** (how strongly patterns play), **Speed**,
**Smoothness** and **Overall power** (a ceiling for everything — patterns,
music and the sliders), and **Channels** — which
motions play patterns and how strongly (e.g. vibration 100 %, air 60 %).

The **sleep timer** (under the player, and in Remote mode) stops everything
the toy plays after 15 minutes to 2 hours: patterns and music fade out over
a few seconds instead of cutting off. Moving a slider meanwhile does not
cancel it.

<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="images/studio-simple-en-dark.webp"><img src="images/studio-simple-en.webp" alt="Remote mode: a card per channel" width="900"></picture>
</p>

**Together** — every toy at once, for two (or more). The jelly orb and
*Off / Soft / Medium / Strong* set all the chosen toys together; *A pattern
for everyone* plays your favourites (or anything from *All patterns…*) on
all of them in step — the first toy leads, the others follow as a group.
Below, a card per toy — **everyone their own way**:

- the switch takes a toy in or out — even mid-pattern: it leaves the
  pattern and switches off, and joins it again at the same moment when
  ticked back (if the leading toy leaves, the next one takes over);
- **Power** — lower for a more sensitive person: the same orb position is
  gentler on this toy (it is the toy's overall power);
- **Starts at** — the weakest level that is still felt (the toy's start
  level), so a soft setting is never "nothing" for one and too much for the
  other;
- **Felt now** shows what this toy actually gives.

These are each toy's own settings, so they also apply in Remote, patterns
and music. Any number of toys can play together — two, three or the whole
drawer.

<p align="center">
  <img src="images/studio-together-en.webp" alt="Together mode in light and dark: one orb for every toy, a card per person" width="900">
</p>

**Create** — opens on a page of big tiles (*Draw*, *Record*, *Import*,
*From audio*) above the whole library as cards with thumbnails, so a
pattern is easy to recognise before opening it.

<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="images/studio-picker-en-dark.webp"><img src="images/studio-picker-en.webp" alt="Create mode: tiles to start and the library as cards" width="900"></picture>
</p>

Drawing and recording happen in a **focus mode**: the work fills the whole
window and everything else hides; a back arrow on the left of the header (or
Escape) leads back to the start page, asking first whether to save unsaved
changes.

- **One chart, every track** — all the pattern's tracks lie on one grid in
  their own colours, and the chart fills the screen. The bright one is being
  edited; tap another curve (or its chip) to bring it forward. *Add track*
  offers every motion, marking those the chosen toy does not have.
- **Points** or **Draw** — tap to add points and drag them, or just draw the
  curve with a finger or mouse. A selected point's time, strength and shape
  show in the bar under the chart.
- **Try it** on the chosen toy, with a moving cursor; edits reach the toy
  without restarting. **Length** in seconds, with optional stretching.
- **On a phone** turn it sideways (or press *Landscape*): the chart takes
  the whole screen.
- ⋯ — duplicate, share, delete. Built-in patterns open read-only with
  **Make a copy**.
- **Record** — one capsule per channel of the toy: slide a finger up and
  down to set that channel's power and feel it right away; a live graph
  shows the last 20 seconds. Several fingers play several channels at once;
  each becomes its own track. Records as long as you like (up to 2 hours),
  and the recording opens in the editor when you stop.
- **Import** — drop a file on the panel or paste a code; **From audio**
  turns a song's loudness into a pattern right in the browser: choose the
  song, then shape its curve with the sliders beside it and pick the motion.

<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="images/studio-editor-en-dark.webp"><img src="images/studio-editor-en.webp" alt="Create mode: three motors of a Lapis on one chart" width="900"></picture>
</p>
<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="images/studio-recorder-en-dark.webp"><img src="images/studio-recorder-en.webp" alt="Recording: one capsule per channel and a live graph" width="800"></picture>
</p>

**Light or dark** follows the Home Assistant theme; *Settings* picks the
accent colours. **On a phone** the modes move to a bar at the bottom, controls grow for
thumbs, and the full-screen button hides the browser — like a music app.

<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="images/studio-mobile-en-dark.webp"><img src="images/studio-mobile-en.webp" alt="Pattern Studio on a phone: Remote, Together and recording" width="900"></picture>
</p>

**Settings** — the gear in the header, three tabs:

- **Appearance** — eight colour themes or two colours of your own, haptic
  ticks on phones that can (sliders, switches, hearts), and *Reduce
  motion*, which switches animations off. Saved in the browser, so everyone
  keeps their own.
- **Security** — the PIN lock (below), and *Lock now* once a PIN is set.
- **About** — the version, links to the source code, documentation, what's
  new and reporting a problem, the licence and the author.

On a phone, swipe left or right to change modes.

<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="images/studio-about-en-dark.webp"><img src="images/studio-about-en.webp" alt="Settings → About: the Pattern Studio logo, version and links" width="520"></picture>
</p>

**PIN lock** — for a tablet the whole household uses. An administrator sets
a 4–8 digit PIN in *Settings → Security*; then the studio asks for it
when opened and after some minutes without touches, like a phone. **Stop
all** works on the lock screen too. It is a curtain, not a safe: anyone who
can use Home Assistant still reaches the toy's entities and the dashboard
card, so use Home Assistant's own users and dashboards for real limits.

<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="images/studio-lock-en-dark.webp"><img src="images/studio-lock-en.webp" alt="The PIN lock screen" width="700"></picture>
</p>

### Sharing patterns 🔗

A pattern is small — a few curves — so the whole of it travels as text.

1. Open it in **Create** and choose **Share** in ⋯.
2. **Copy** the share code (it starts with `LWP1:`) and send it in any
   messenger, mail or note.
3. The other person opens Pattern Studio and presses **Ctrl+V** (or pastes
   it in **Import**). The pattern opens in the editor; **Save** puts it in
   their library.

What is inside: the pattern's JSON (name, tracks, keyframes), compressed
with zlib and written in URL-safe base64 after `LWP1:`. Nothing is uploaded
anywhere — no server, no account, no link that expires; the code *is* the
pattern. It plays on any toy, adapted to what that toy has. A code also
works directly in automations: `lovense_wevibe.play_pattern` with
`pattern: "LWP1:…"`.

The same dialog downloads **JSON** (the readable form of the same thing)
or **funscript** (for players and other apps), and shows the pattern as
**Lovense pattern** text (`V:1;F:v,r;S:100#…`) for tools that read that
format.

### Music 🎵

The **Patterns** player also takes audio — not to play it aloud, but to feel
it. Bass and beats drive vibration and thrusting, melody turns rotation,
overall loudness drives the air pump.

- **With Music Assistant**: in MA open *Settings → Player providers → Add →
  Home Assistant media players* and tick your toy's *Patterns* player. Now
  the toy is a player in MA — your queue, radio and streaming services. Put
  the toy and your speakers in a *Universal group* to hear and feel at once.
- **Without MA**: *Browse media → Media* in the toy's player, or
  `media_player.play_media` with a stream URL.
- **Not in sync with the speakers?** Speakers buffer audio; raise the toy's
  **Music delay** (device page → configuration) until the beats line up —
  start around 500 ms.

### Play together 💞

The simplest way is Pattern Studio's **Together** tab (above). Under the
hood it groups toys like speakers — also available directly: the group
button in a toy's **Patterns** player dialog, or `media_player.join`. The first toy leads — its pattern, music or follow mode
plays on every toy in the group at the same moment, each through its own
motions, intensity and maximum level. Pause or stop any member to pause or
stop the group; removing a toy from the group (`media_player.unjoin`)
switches it off.

### Follow anything 📈

`lovense_wevibe.follow` lets another entity drive a toy live: a heart-rate
sensor, a dashboard slider (input number), noise level, a lamp's brightness.
Its range comes from the entity (or set `min` / `max`), and the toy's
intensity and maximum level apply:

```yaml
action: lovense_wevibe.follow
data:
  device_id: YOUR_TOY_DEVICE_ID
  entity_id: input_number.toy_power
```

### Emergency stop 🛑

`lovense_wevibe.stop_all` stops **every** toy at once — patterns, music,
groups, follow mode — and disconnects game clients. It is also the red
**Stop all** button in Pattern Studio, and the *Emergency stop* blueprint
puts it on any button, remote or door sensor. For a dashboard:

```yaml
type: button
name: Stop all toys
icon: mdi:stop-circle
tap_action:
  action: perform-action
  perform_action: lovense_wevibe.stop_all
```

### Blueprints

Ready-made automations — press *Import*, fill in the form:

| Blueprint | What it does | |
|---|---|---|
| **Buzz on an event** | A few short pulses when the doorbell rings, a message arrives, a timer ends | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FFLab-Projects%2FLovense-WeVibe-Home-Assistant-integration%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flovense_wevibe%2Fbuzz_on_event.yaml) |
| **Session on a schedule** | A pattern at a set time on chosen days, stops by itself | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FFLab-Projects%2FLovense-WeVibe-Home-Assistant-integration%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flovense_wevibe%2Ftimed_session.yaml) |
| **Follow a sensor while a switch is on** | Heart rate, noise, a dashboard slider drive the toy live | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FFLab-Projects%2FLovense-WeVibe-Home-Assistant-integration%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flovense_wevibe%2Ffollow_while_on.yaml) |
| **Play along with a media player** | A pattern while the TV plays, stop on pause | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FFLab-Projects%2FLovense-WeVibe-Home-Assistant-integration%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flovense_wevibe%2Fplay_with_media.yaml) |
| **Emergency stop** | Any button, remote, door or person stops every toy at once | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FFLab-Projects%2FLovense-WeVibe-Home-Assistant-integration%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flovense_wevibe%2Femergency_stop.yaml) |
| **Wake-up alarm** | A pattern starts as a whisper before the alarm time, reaches full strength at it, stops by itself | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FFLab-Projects%2FLovense-WeVibe-Home-Assistant-integration%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flovense_wevibe%2Fwake_up_alarm.yaml) |
| **Battery low** | A reminder to charge — a notification in Home Assistant or on your phone | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FFLab-Projects%2FLovense-WeVibe-Home-Assistant-integration%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flovense_wevibe%2Flow_battery.yaml) |
| **Voice commands** | Control a toy through Assist (see below) | [![Import](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FFLab-Projects%2FLovense-WeVibe-Home-Assistant-integration%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flovense_wevibe%2Fvoice_commands.yaml) |

### Voice commands 🎙️

The *Voice commands* blueprint teaches Assist a few phrases for one toy, in
English and Russian. Everything runs on your Home Assistant: with a local
voice pipeline (Whisper + Piper, or typing in the Assist dialog) nothing
leaves the house.

| Say | It does |
|---|---|
| *vibration 40 percent* | Vibration at 40 % (0 stops), with an automatic stop |
| *play the pattern Ocean 03* | Plays a pattern by name |
| *stronger* / *weaker* | Overall power ± 15 % |
| *next pattern*, *pause the toy*, *resume the toy* | The player |
| *stop the toy* | Stops it |
| *stop the toy in 20 minutes* | The sleep timer |

Every list of phrases is editable in the blueprint form — add your own
words, `[optional]` parts and `(a|b)` alternatives.

### Automations

A few ideas of your own — use the visual editor or YAML:

```yaml
# A short buzz when someone rings the doorbell
triggers:
  - trigger: state
    entity_id: binary_sensor.doorbell
    to: "on"
actions:
  - action: lovense_wevibe.vibrate_for
    data:
      device_id: YOUR_TOY_DEVICE_ID
      level: 8
      minutes: 0.1
```

```yaml
# Relax for 20 minutes at bedtime, then stop by itself
triggers:
  - trigger: time
    at: "23:00:00"
actions:
  - action: lovense_wevibe.play_pattern
    data:
      device_id: YOUR_TOY_DEVICE_ID
      pattern: generated:wave  # or the name of any pattern
      intensity: 40
      minutes: 20
```

```yaml
# Stop everything when the front door opens
triggers:
  - trigger: state
    entity_id: binary_sensor.front_door
    to: "on"
actions:
  - action: lovense_wevibe.stop_all
```

All actions and options: [advanced guide](docs/advanced.md#actions).

### Games and video sync 🎮

Turn on the optional **Buttplug server** (*Add Integration → Lovense &
WeVibe → Enable the Buttplug server*) and point games or script players that
support Intiface at `ws://<home-assistant-ip>:12345`. It runs on its own
port, local network only by default. Details:
[advanced guide](docs/advanced.md#buttplug-server-games-video-sync).

## 🔒 Privacy and safety

- **Everything is local.** No cloud, no account, no telemetry.
- **Maximum level** per toy (*Configure* on the device) caps every slider,
  pattern, music and game.
- **Timers stop by themselves**, and after a lost connection nothing starts
  again on its own.
- **Discretion**: Home Assistant keeps a history of every change. A few lines
  in `configuration.yaml` keep the toys out of history and the logbook, and
  out of voice assistants — see the
  [privacy checklist](docs/advanced.md#privacy-checklist).

## ❓ Troubleshooting

<details>
<summary><b>The toy is not discovered</b></summary>

- Close the Lovense Remote / We-Vibe app and turn the phone's Bluetooth off —
  a connected toy stops advertising.
- Switch the toy off and on; move it closer to an adapter or proxy.
- ESPHome proxies need `bluetooth_proxy: active: true`; active scanning
  (`esp32_ble_tracker: scan_parameters: active: true`) helps too.
- Still nothing? *Add Integration → Lovense & WeVibe → Add a toy* lists every
  supported toy Home Assistant can hear. Some We-Vibe models with generic
  Bluetooth names (Sync, Wish, Nova…) are only added this way.

</details>

<details>
<summary><b>It connects, then drops</b></summary>

- Each connected toy uses one of a proxy's connection slots (3 by default);
  a repair issue appears when they are all busy.
- Distance and walls matter; an Ethernet-powered proxy is the most stable.
- Moving between rooms: the link stays on the first proxy until it drops,
  then reconnects through the nearest one within seconds.

</details>

<details>
<summary><b>My toy only vibrates / is shown with a generic name</b></summary>

Your model is probably new. It still works as a basic vibrator; the log says
which model code it reported. Please
[open a "New device" issue](https://github.com/FLab-Projects/Lovense-WeVibe-Home-Assistant-integration/issues/new?template=new_device.yml)
with the device's diagnostics — adding a model is usually a one-line change.

</details>

<details>
<summary><b>Music Assistant does not list the toy</b></summary>

Add MA's *Home Assistant* plugin provider first, then the *Home Assistant
media players* player provider, and tick the toy's *Patterns* player in its
settings.

</details>

<details>
<summary><b>Pattern Studio is not in the sidebar</b></summary>

Reload the browser page after installing or updating. If it is still
missing, check that it is not hidden in your profile's sidebar settings.

</details>

When reporting a bug, attach the device's diagnostics (*device page → ⋮ →
Download diagnostics*) — addresses are redacted.

## 📱 Supported devices

**Lovense** — 36 models including Lush, Hush, Nora, Max, Edge, Domi, Ferri,
Gush, Ridge, Gravity, Solace and the Sex Machine. **We-Vibe** — 23 models
including Sync, Chorus, Nova, Melt, Moxie, Wand and Bond. Full list with what
each toy can do: [SUPPORTED_DEVICES.md](SUPPORTED_DEVICES.md). Tested on real
hardware: Lovense Nora and Max 2 — tell us about yours!

## 🤝 Contributing

Have a toy that is missing or misbehaves? Want to translate the integration
or improve patterns? Everything you need — including a step-by-step
**[Add your toy](CONTRIBUTING.md#add-your-toy)** guide — is in
[CONTRIBUTING.md](CONTRIBUTING.md). Bug reports and ideas are welcome in the
[issues](https://github.com/FLab-Projects/Lovense-WeVibe-Home-Assistant-integration/issues).

## 📄 License and credits

BSD 3-Clause. Protocol logic and device tables come from the open
[Buttplug](https://buttplug.io) project (© Nonpolynomial Labs, LLC,
BSD 3-Clause) — see [LICENSE](LICENSE) and [NOTICE](NOTICE). Lovense and
We-Vibe are trademarks of their owners; this is an independent community
project.
