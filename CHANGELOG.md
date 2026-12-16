# Changelog

## 0.21.0

New toys, learnt from the Lovense app's own Bluetooth traffic, and faster
reconnects.

- **Programs on the toy** (Gemini, Edge and other Lovense toys that keep
  patterns): a new **On the toy** tab in Pattern Studio and on the card
  lists what the toy's own button plays, with thumbnails read from the toy;
  keep a copy in *Mine* or remove one. **Write to the toy** in any
  pattern's ⋯ menu stores it as a program — one channel (the strongest
  vibration), 10 strength steps, 10 a second, up to a minute — with a
  progress bar; hiding it does not stop the upload. The integration finds
  out by itself whether a toy keeps programs.
- **Spinel: heating and turbo** — switches on the device page, in *Remote*
  and on the card, plus the turbo's duration (15–60 s). The toy reports
  changes on its own (a swapped attachment, a burst that ended) and the
  switches follow. *Stop all* switches both off.
- **Gemini: light colour** — red, green or blue, next to the indicator in
  *Lights* and as a select on the device page.
- **Faster reconnects**: a toy switched on again is picked up within a
  couple of seconds — no more waiting up to a minute or reloading the
  device. Home Assistant only reports advertisements that changed, so a toy
  coming back with the same one used to be noticed only by a slow retry
  timer. Now the integration watches when the toy was last heard; while it
  is off, it makes no attempts at all, so proxies are not kept busy.
- Replies that a toy sends without the closing `;` (the Spinel's turbo
  state) no longer get stuck or swallow the next reply.
- **Diagnostics** hold the toy's raw answers to a few read-only questions
  (model, capabilities, parts, programs, lights, heating, turbo), to help
  support new models.
- **Supported devices** list an *Extras* column (light ring and colour,
  heating, turbo, programs); Gemini and Spinel are confirmed.

## 0.20.0

- **Power off** next to *Stop* in Pattern Studio's header and on the
  dashboard card. It asks first, then switches the toy off completely, as
  holding its button does: the toy leaves Bluetooth and only its own button
  turns it back on.
- **Lights**: the indicator of Lovense toys (and the Domi's light ring) is a
  switch now, as in the Lovense app — on the device page, in *Remote* and on
  the card. The toy keeps the setting itself.
- **Battery**: a toy that answers 0 % right after waking up (seen on the
  Max 2) is asked again a few seconds later instead of showing 0 % for a
  minute or until a reload; an unanswered reading is retried sooner too.
- **Draw** no longer stretches past the screen: the chart is sized to what
  is visible, also where Home Assistant does not give the panel a fixed
  height. On short phones the hint gives its lines to the chart.

## 0.19.0

- **Settings** — one gear in the header instead of the palette and the
  padlock, with three tabs: **Appearance** (themes, haptics, reduce
  motion), **Security** (set, change or remove the PIN, auto-lock minutes,
  *Lock now*; non-admins see the state and can lock) and **About** — the
  Pattern Studio logo in your accent colours (a light runs along the wave,
  still under *Reduce motion*), the version, links to the source code,
  documentation, what's new and reporting a problem, the licence and
  *For ❤️ by f1x6r*.
- The credits line is gone from the bottom of the pages; it lives in
  *About*.

## 0.18.0

A review before publishing: permissions, leftovers, documentation.

- **Permissions**: Pattern Studio's commands and the integration's own
  actions now check who is asking, per toy. Regular users drive toys and
  keep the shared library as before; **read-only users** can look and stop,
  but no longer drive a toy or change the library (they could before);
  importing from a link stays admin-only, now in the `import_pattern`
  action too. Stopping is never refused. See *Privacy checklist* in the
  advanced docs.
- **Phones**: in Patterns, the sliders that shape the playing pattern sit
  right under the player, the library below (the dashboard card too).
- No more "Unable to remove unknown job listener" when Home Assistant stops,
  and no deprecated device-registry call.
- Cleanup: the old sidebar-library styles, unused strings and the
  leftover "back to the editor" pill are gone; the frontend passes ESLint
  (no unused or undefined names).
- Docs: screenshots as WebP (12 MB → 2 MB), current entity names, a
  *who may do what* list, every link checked.
- The credits link to the author's GitHub.

## 0.17.0

- **Smooth playhead**: the player's position was sent with a stale
  timestamp, so every slider move made the playhead leap ahead; the
  position is now stamped when it is read. The studio also draws state
  bursts once per frame.
- **Favourites** on Create's start page change only the heart (the grid no
  longer redraws).
- **Leaving the editor** asks *Save the changes?* (Save / Don't save /
  Cancel) on the way out, instead of later when something else is opened.
- **From audio** in two steps: choose the song, then its curve with the
  sliders and the motion beside it.
- **Focus mode fills the window**: the editor and the recorder use the full
  width and height, without page scrolling (windowed or full screen).
- **Together**: ticking a toy out takes it out of a running pattern (it
  switches off), ticking it back joins it at the same moment; if the
  leading toy leaves, the next one takes over (`together/members`). The
  player is centred. Any number of toys can play.
- **Phone dock**: narrower, icons only, the chosen one in colour.
- The header title is bold, *Studio* in the accent colours.
- **Credits**: *With ❤️ for ❤️ by f1x6r* with a GitHub link and the version
  at the bottom of the studio and in the theme dialog.

## 0.16.0

- **Together** — a fourth mode in Pattern Studio, for two (or more):
  - one jelly orb and *Off / Soft / Medium / Strong* for every chosen toy
    at once;
  - *A pattern for everyone*: favourites as chips, *All favourites* in
    turn, or anything from *All patterns…*, playing on every toy in step
    (the first toy leads a media_player group, the others follow);
  - a card per toy — **everyone their own way**: take it in or out,
    **Power** (lower for a more sensitive person — the toy's overall power)
    and **Starts at** (the toy's start level), with what it gives right now.
  - WebSocket `together/level`, `together/play`, `together/stop`.
- Screenshots in the README follow GitHub's light or dark theme; the
  Together mode is shown in both at once.
- The dashboard card keeps its text colour on any theme.

## 0.15.1

- **One surface**: the header takes the page's own colour — no coloured
  bar; the wave logo carries the accent.
- **Play is felt at once**: a library pattern that opens in near silence
  (some pack sessions warm up for half a minute) starts at its first felt
  moment, and a pack session plays its first 90 seconds right away while
  the whole of it is composed in the background, then carries on
  seamlessly. Pack noise curves now draw from their own generators, so the
  start of a session is the same however much of it is built (the pack's
  sessions changed slightly; thumbnails regenerated).
- **Player picture**: the pattern drawing and the idle wave no longer
  vanish after switching modes and back.
- **Lock screen** fits the panel exactly: it covers the header too, the
  keypad grows and shrinks with the space (container units) and nothing
  scrolls; on short screens the heading steps aside first.

## 0.15.0

The editor, reworked to be obvious at first sight.

- **Focus mode**: drawing and recording hide everything else — the mode
  switcher, theme and lock buttons. A back arrow on the left of the header
  (or Escape) returns to the start page, which offers *Back to «…»* for the
  pattern you left (an orange dot: not saved yet).
- **Editor**: the name, *Loop*, *Try it*, *Save* and a ⋯ menu (duplicate,
  share, delete) sit in one row of capsules; the tools (*Points* / *Draw*,
  with icons) and the tracks sit above the chart, and the chart fills the
  screen. Under it, a bar with the length and zoom — or, when a point is
  selected, its time, strength, shape, delete and *Done*. Built-in patterns
  open with *Make a copy*. *Draw* on the start page opens with the brush.
- **Phones**: on its side the chart takes the whole screen; *Landscape*
  turns it there (full screen + orientation lock where the browser allows,
  a hint on iPhones).
- **Recording**: narrow capsules instead of wide columns, a live graph of
  the last 20 seconds, a round record button, and two switches — *Feel it
  on the toy* and *Hold the level*. Stopping opens the recording in the
  editor.
- **Import** and **From audio** restyled: a big drop zone, «or», the
  funscript question only when a funscript is in sight (as two buttons),
  the audio track as coloured chips, the preview once a song is read.
- The header's «Stop all» label was rendered at chart-label size; fixed.

## 0.14.0

A tidy-up round: everything that was found in testing, plus a pass over
the wording.

- **Friendlier words**: the first mode is now **Remote** («Пульт»), the
  library filters are Basics / Collection / Mine, and the pattern sliders
  carry a short hint each — **Pattern strength**, **Speed**, **Smoothness**
  and **Overall power** (was Intensity / Tempo / Volume). The number
  entities got the same names; entity IDs you already have stay as they are
  (new installs get `number.<toy>_pattern_strength` / `_pattern_speed`).
- **Mobile**: the mode switcher is a floating glass bar pinned to the bottom
  of the screen, always within reach.
- **Every checkbox is a jelly switch**, the accent colours reach Home
  Assistant's own controls (switches, focus rings), and the toolbar shows a
  wave logo.
- **Reduce motion** (was «Calm») now switches animations off entirely —
  only the player's playhead keeps moving.
- **Fixed**: «New playlist» and ⋯ opening a pile of dialogs at once (event
  listeners were added again on every redraw); a ♥ redrawing the whole
  panel; the panel blinking when the toy list hadn't changed; the theme
  dialog sometimes opening the colour picker by itself; the lock screen
  drifting, squashing the keypad on phones and overflowing the frame on
  desktop.
- **Built-in patterns** can't be renamed, but their ⋯ menu now has
  **Save a copy** — the copy is yours to rename and edit.
- Empty states got the same minimalist icons everywhere, «Mine» included,
  with a button to create your first pattern; the «All» tab has an icon.

## 0.13.1

- **No more stalls when a pack pattern starts**: composing it yields to Home
  Assistant now and then (it runs in a worker thread, which used to starve
  the event loop on slow boxes like the Green), playing and drawing the same
  pattern compose it once, and rotation is computed with a binary search.
  The studio draws long curves in one pass instead of searching every point.
- **Pause works every time**: the play/pause and repeat buttons no longer
  redraw their icon on every update (a click that started on the old icon
  was lost).
- The idle wave in the player no longer restarts on every update.
- **Rename your patterns**: ⋯ on any pattern (player library and Create's
  cards) adds it to a playlist, opens it in the editor, and renames or
  deletes your own (`lovense_wevibe/patterns/rename`).
- The chosen mode keeps its colour on hover, glows, and boings when pressed
  again. The orb is firmer — small quick wobbles like jelly; the quick
  buttons stretch it when stronger and squash it when weaker.
- An empty Playlists tab shows an icon and a button to make one.

## 0.13.0

- **Favourites and playlists**, per Home Assistant user: a ♥ on any pattern,
  your own playlists; both play in turn (next / previous follow them) and
  the player shows which one is playing (`queue_name`). WebSocket
  `user/*` and `patterns/play_queue`.
- **Patterns mode rearranged**: the library sits beside the player in three
  tabs (Favourites, Playlists, All) with thumbnails; intensity, tempo,
  smoothness, volume and the channels share one card below. A ✕ clears the
  player (`media_player.clear_playlist`).
- **Create mode starts on a page**: big tiles (draw, record, import, from
  audio) and the whole library as cards with thumbnails, instead of the
  side drawer.
- **Thumbnails**: every pattern has one (`preview` in the library list); the
  pack's are shipped (`pattern_pack_previews.json`,
  `tools/generate_pack_previews.py`), so nothing is composed to show them.
- **A jelly orb**: drag it to set every channel at once; it stretches,
  wobbles and settles with a spring (animated only while it moves).
- **Look and feel**: eight colour themes or your own two colours, haptic
  ticks on phones, a calm mode; saved per browser and shared with the card.
  Springier switches, sliders and buttons; swipe between modes on a phone.
- The idle wave in the player loops without a seam; the playhead glides
  instead of stepping.


- **Dashboard card** `custom:lovense-toy-card`: the studio's Simple or
  Patterns screen for one toy, with connection, battery and a stop button;
  in the card picker with a visual editor. The pencil in its library opens
  the pattern in Pattern Studio.
- **Sleep timer**: `lovense_wevibe.sleep_timer` and a dropdown under the
  player (and in Simple mode) stop everything a toy plays after 15 minutes
  to 2 hours; patterns, music and follow mode fade out over a few seconds.
  The timer survives moving a slider; the player shows it as
  `sleep_timer_ends`. Every automatic stop (`minutes`) fades out the same way.
- **PIN lock for Pattern Studio**: an administrator sets a 4–8 digit PIN
  (padlock in the header); the studio asks for it when opened and after a
  while without touches. Stop all stays usable on the lock screen. Stored as
  a salted PBKDF2 hash; wrong PINs are slowed down.
- **Gentle start**: `play_pattern` takes `fade_in` — minutes to rise from a
  whisper to the intensity. A slider touched meanwhile wins.
- **Blueprints**: *Wake-up alarm* (rises to full strength at the alarm
  time, then stops by itself), *Battery low* (a reminder to charge, any
  notification), *Voice commands* (Assist phrases in English and Russian:
  level, pattern, stronger/weaker, next, pause, stop, stop in N minutes).
- **Motion sensors, experimental**: `lovense_wevibe.probe_motion` asks a
  Lovense toy for its accelerometer stream for a few seconds and reports
  what came back — the first step toward toy-to-toy control.


- **Pattern Studio in three modes**, chosen at the top (at the bottom on a
  phone) and remembered:
  - **Simple** — a card per channel of the chosen toy: power slider, on/off
    switch, *Off / Soft / Medium / Strong* for all, an orb that breathes
    with the output.
  - **Patterns** — a player: now playing with the pattern's curve and
    progress, previous / play-pause / next, shuffle, repeat, intensity,
    tempo, smoothness, volume, per-channel on/off and power, and the
    library with search and folders (tap to play, pencil to edit).
  - **Create** — the editor, recording, import, audio and sharing.
  - The header shows the toy's connection and battery, a full-screen button
    and *Stop all*. Everything goes through the toy's own entities, so the
    panel and dashboards always agree.
- **One chart for all tracks**: every track of a pattern on one grid in its
  own colour; the active one is bright and editable, a tap on another curve
  or its chip brings it forward. *Add track* also offers the toy's extra
  motors and marks motions the toy does not have.
- **Recorder with a column per channel**: each column is one output's power
  (rotation: up and down from the middle for the two directions); several
  fingers record several channels at once, each into its own track.
- **Own dropdowns** instead of the system ones (which look out of place,
  especially on Windows): keyboard, type-to-find, flip up near the bottom.
- **Mobile layout**: a bottom mode bar, bigger controls, full screen.
- **Share codes by paste**: Ctrl+V of a `LWP1:` code (or a Lovense pattern)
  anywhere in the panel opens it; *Import* has a field to paste one.
- **Pattern pack 2.0**: 100 sessions of 8–20 minutes in ten characters
  (wave, pulse, heartbeat, tease, edge, climb, ocean, storm, spiral, drift).
  Every session drives all motions — three motors, rotation with direction
  changes, air, thrusting — each with its own rhythm, never in lockstep.
  Composed in code (`pattern_pack.py`) on first play instead of a 1 MB JSON
  file; the few most recent stay in memory.
- **Power per motion in patterns**: *Vibration / Rotation / Air /
  Oscillation power* numbers (toys with several kinds of outputs), e.g.
  vibration 100 % with air 60 %.
- WebSocket `lovense_wevibe/toy`: a toy's entities by role and its outputs.
- Docs: how sharing works, new screenshots of every mode and of the phone
  layout.

## 0.10.1

- Docs: screenshots of a real device page (controls, configuration, battery,
  connection). The repository is the integration only: the early research
  notes and the separate MuSE broadcaster ESPHome component are gone (both
  remain in the git history).
- **Perceptual output curve**: zero stays zero, any other level starts at a
  new *Start level* (device configuration, 0–50 %, default 15 %) and rises
  evenly from there — low volume or a quiet pattern no longer fades into
  "off". The volume no longer squares rotation and air.
- **Maximum level is proportional** to each output's range (half of the
  Max's air pump 0–3, of a We-Vibe's 0–15), instead of an absolute 0–20 cap.
- **Air pump (Lovense Max)**: level changes at most every 1.5 s, so the pump
  has time to inflate or deflate; switching off is immediate.
- **Pattern Studio shows steps**: on outputs a toy plays in a few steps (the
  Max's air pump has 3) a dashed staircase shows the levels the toy really
  gets, for the chosen toy's start level, volume and intensity.
- CI: HACS recognises the license again (the attribution lives in NOTICE
  only); hassfest no longer sees HTML in the Buttplug port hint; brand logos
  in the sizes hassfest expects; manifest lists its category
  (`health_wellbeing`) and connectivity (`bluetooth`). A test keeps
  tag-like text out of translations.

## 0.10.0

- **New look**: a soft gradient logo, and a calmer Pattern Studio — rounded
  cards and pill buttons, gradient fills under the curves, a glowing
  playhead riding on every lane, smooth drawer and dialog animations, a
  breathing pad while recording, an animated wave on the empty screen
  (reduced-motion settings are respected).
- **Emergency stop**: `lovense_wevibe.stop_all` stops every toy, pattern,
  song, group and follow mode and disconnects Buttplug clients; a red
  *Stop all* button in Pattern Studio.
- **Play together**: toys group like media players (`media_player.join` /
  `unjoin`); the leader's pattern, music or follow mode drives every member
  in the same tick, each with its own outputs, intensity and limit.
- **Follow an entity**: `lovense_wevibe.follow` lets a sensor, an input
  number or an attribute (a lamp's brightness) drive a toy live.
- **Blueprints**: buzz on an event, session on a schedule, follow a sensor
  while a switch is on, play along with a media player, emergency stop —
  with one-click import buttons in the README.
- **Documentation** rewritten for everyday users: features at a glance,
  quick start, dashboard and automation examples, troubleshooting, Pattern
  Studio screenshots; technical details moved to `docs/advanced.md`
  (EN/RU). `CONTRIBUTING` in English and Russian with an "Add your toy"
  guide; issue templates for new devices, bugs and ideas.
- **Add your toy in one entry**: `device_overrides.py` adds or fixes models
  on top of the generated Buttplug tables; a toy reporting an unknown model
  code is named in the log with a link to the new-device form.
- `SUPPORTED_DEVICES.md` is generated (`tools/generate_supported_devices.py`)
  with model codes and ✅ for models tested on real hardware; a test keeps
  it current. Translation tests cover every language file.

## 0.9.0

Patterns, rebuilt around one format and one library — plus Pattern Studio
and music. Coming from 0.7.x, read 0.8.0 too: toys have to be removed and
added again.

- **Pattern format v2**: keyframe tracks per output (vibration, rotation,
  air, oscillation, or per motor) with step/linear/ease interpolation and
  values 0-1, scaled to each toy at playback — one pattern plays on any toy.
- **Shared library** with three folders: your patterns (`.storage`), four
  generated ones and the 100-pattern pack (now shipped inside the
  integration). Built-in names are translated (RU/EN). Saved presets from
  0.8.0 move into the library automatically.
- **Import**: funscript (intensity from stroke speed or position, axis files
  such as `*.twist.funscript`), Lovense Pattern and PatternV2, CSV, sequences
  and share codes — from the toy's *Configure → Import a pattern* (file
  upload or link) or the `import_pattern` action. Export to share code,
  JSON, funscript or Lovense with `export_pattern`.
- **Player**: one 100 ms playback loop for everything; intensity (gain),
  tempo and smoothness apply to any pattern; shuffle and repeat (one / all /
  off); automatic stop with `play_pattern minutes`.
- **Entities**: new «Pattern» select; «Pattern step time» became «Pattern
  tempo» (%), intensity is now a percentage; «Save preset» became «Save
  pattern».
- **Actions**: `play_pattern`, `import_pattern`, `export_pattern`,
  `delete_pattern` (`play_sequence` is gone — `play_pattern` takes sequences).
- **WebSocket API** (`lovense_wevibe/patterns/*`, `lovense_wevibe/toys`) used
  by the Pattern Studio; open to every user, like the panel.
- **Pattern Studio** (sidebar panel, all users): library with search, a
  keyframe editor per track (add, drag, delete, exact values, transitions,
  zoom, keyboard), save / duplicate / delete, and live preview on a toy with
  a moving cursor; edits reach the toy without restarting. Plain web
  component, no build step; RU/EN, follows the Home Assistant theme.
- **Pattern Studio, part 2**: real-time recording on a pad (intensity and
  rotation, the toy follows live, up to 2 hours), freehand drawing, a length
  field with stretch, import by file, drag and drop or link (admins),
  patterns from audio files (analysed in the browser), sharing (code,
  Lovense text, JSON / funscript download), track and category colours, and
  in-panel dialogs instead of browser pop-ups.
- **Patterns fit any toy** (`channels.py`): tracks without a matching
  output move to a free output of another kind (Nora rotation → Max air and
  back, second vibrator → rotation), the rest follow the main track; the air
  pump gets a smoothed value. An *Adapt patterns* switch per toy turns this
  off (direct matches only). The studio shows the mapping for the chosen
  toy, and recording's left–right axis drives the toy's second output
  (rotation, constriction or oscillation).
- **Pattern Studio**: the library moved into a drawer (*Patterns* button),
  the editor takes the whole width.
- **Music**: the patterns player plays audio on the toy — Music Assistant
  (via its *Home Assistant media players* provider), media sources or any
  `http(s)` stream. ffmpeg splits the sound into bass, mids and highs; beats
  and an automatic gain drive vibration, a second motor, rotation (turning
  around every 16 beats), oscillation and air through the same channel plan
  as patterns. New *Music delay* setting to line the toy up with speakers.
  The media browser also lists Home Assistant's audio. New dependencies:
  `ffmpeg`, `media_source`.
- **WebSocket**: `patterns/plan`, `patterns/live` (direct control with a 2-second watchdog),
  `patterns/convert`, `patterns/fetch` (admins only).
- **Fix**: mode and library names were hard-coded in English.
- Removed: `tools/import_community_pattern.py` (use the import step or
  action), the old pattern engine and preset storage.

## 0.8.0 (breaking: remove and re-add toys)

Core rewrite: a reliable and safe base for the next features.

- **Security**: the Buttplug server is now opt-in (its own config entry),
  listens on its own port (default 12345, like Intiface) instead of Home
  Assistant's HTTP port — so it is never reachable through Home Assistant
  Cloud — accepts local-network clients only by default and can require a
  secret token in the URL. The unauthenticated `/api/lovense_wevibe/ws` and
  `/api/buttplug/ws` endpoints are gone.
- **Setup without the toy**: the model is identified once in the config flow
  (with a progress step) and stored; entities exist while the toy is off and
  become available when it connects. No more endless "retrying setup".
- **Discovery**: generic UUIDs (0xFFF0, Nordic UART) and generic WeVibe names
  (Sync, Classic, Wish, Nova, Wand, Bond) no longer trigger discovery; the flow
  aborts for unsupported devices; manual add can no longer create duplicates.
- **Connections**: immediate reconnect on advertisement with backoff and a
  retry timer; retries re-pick the best adapter/proxy; GATT service cache is
  used (and cleared when stale); a repair issue when every proxy is out of
  connection slots; per-connection tasks are cancelled with the link (fixes
  stacked keepalive loops after fast reconnects).
- **Commands**: outputs are coalesced (max 20 writes/s, latest value wins);
  requests no longer block writes while a reply is awaited; replies are
  matched to their request; Mply snapshots are batched.
- **Fix**: dual-motor Lovense toys (Edge, Gemini, Dolce, …) now get the
  documented `Vibrate1:N;` / `Vibrate2:N;` instead of `Vibrate:1:N;`.
- **Fix**: Buttplug device indices stay stable for the whole session (a
  disconnecting toy no longer shifts commands to another toy); malformed
  messages are answered with errors instead of exceptions.
- **Fix**: restored pattern settings now reach the pattern engine; the
  stroker position entity no longer crashes on restore.
- **Safety**: sliders start at 0 and reset on disconnect; patterns stop on
  link loss and never resume by themselves; every toy is stopped when Home
  Assistant shuts down.
- **Actions**: `stop`, `vibrate_for`, `play_sequence` target devices and are
  registered once (`vibrate_pattern` is now `play_sequence`).
- **Entities**: new Stop and Power off buttons; the Model and Firmware sensors
  are gone (shown on the device page); pattern output switches only for toys
  with several output types; icons via icons.json.
- **Housekeeping**: `entry.runtime_data`, push updates instead of a
  coordinator, translated errors, redacted diagnostics (scanner, RSSI, last
  error), presets in `.storage/lovense_wevibe.presets`, tests against a real
  Home Assistant, hassfest + HACS validation in CI, release workflow that
  actually attaches the zip, NOTICE with the Buttplug attribution.

## 0.7.6

- **Revert**: the «Disable activity publishing» switch (0.7.3-0.7.5) is
  removed — masking/freezing entity states could not reliably stop HA
  logbook entries and regressed the media player. Privacy is now handled on
  the Home Assistant side with `logbook:` / `recorder:` exclude filters
  (ready-made snippet in the README).

## 0.7.2

- **Fix (critical)**: the manifest still declared `"domain": "buttplug"` —
  Bluetooth discovery tried to open the config flow for the old domain and
  failed with «Invalid handler specified» / `UnknownHandler`. The manifest
  domain now matches the folder (`lovense_wevibe`), and
  `tools/validate_manifest.py` guards folder/domain consistency forever.

## 0.7.1

- **Fix**: brand images moved to `custom_components/lovense_wevibe/brand/` —
  Home Assistant 2026.3+ serves custom-integration branding from that
  subfolder («icon not available» is gone); the root copies remain for older
  HA. `tools/generate_icons.py` now writes both locations.

## 0.7.0 (breaking)

- **BREAKING**: the integration folder/domain renamed `buttplug` →
  `lovense_wevibe`. Entity IDs now start with `lovense_wevibe_*`, services
  are `lovense_wevibe.vibrate_pattern` / `lovense_wevibe.vibrate_for`, and
  the WebSocket endpoint is `/api/lovense_wevibe/ws`. Old config entries
  must be removed and the devices re-added. Saved presets migrate
  automatically from the old `.storage/buttplug` file, and the legacy
  `/api/buttplug/ws` route stays registered for older clients.

## 0.6.5

- **Change**: display name is now **Lovense & WeVibe** (brand discoverability
  in the Marketplace/HACS search); the internal domain stays `buttplug`.
  Added «Not affiliated / Не аффилирована» disclaimers and a
  [SUPPORTED_DEVICES.md](SUPPORTED_DEVICES.md) device list (59 models).

## 0.6.4

- **New**: the media player gained a power button (`TURN_OFF`) — one tap
  powers the toy off completely.
- **Cleanup (minimal UI)**: removed the «Pattern mode» select (the player
  selects modes) and the «Stop» button (the player stops/pauses); the button
  platform now only carries «Save preset».
- **New**: the Lovelace editor card has optional sliders for pattern
  intensity, speed and smoothness (`intensity` / `speed` / `smoothness`
  entity ids in the card config).
- **Analyst pass**: progress bar support in the player
  (`media_position_updated_at`), the media library no longer lists the
  internal «custom» mode, dead code removed, the unauthenticated WebSocket
  endpoint documented, entity-stub fidelity fixed.

## 0.6.3

- **Fix**: pause now really pauses — outputs are zeroed (the toy goes quiet)
  while the pattern phase freezes; resume continues from the same point.
- **Fix**: next/previous with fewer than two saved presets now cycle the
  built-in modes instead of doing nothing.
- **Change**: at low player volume the secondary outputs (air, rotation,
  oscillation) fall off quadratically and cut to zero below 10 % volume —
  the volume knob now leads the whole toy.

## 0.6.2

- **Fix**: the media player now declares `PLAY_MEDIA`, so `play_media`
  (sequence playback from cards/scripts) actually works.
- **Change**: player volume is the **global power scale** — one knob scaling
  vibration, air and rotation alike (pattern intensity stays its own entity).
- **Change (minimal integration)**: removed the duplicated «Preset pattern»
  select — the media player's library is the single source of presets.
- **Change**: community-pattern import moved OUT of the integration into
  `tools/import_community_pattern.py` —
  a standalone script that downloads funscript/CSV by URL and pushes it into
  HA via the WebSocket API (sets the sequence text entity, presses Save).
- **Change**: the Lovelace editor card now saves through the text entity +
  save button; the import UI was removed from the card.

## 0.6.1

- **New**: `buttplug.import_pattern` service — imports community patterns as
  named presets: Funscript JSON, CSV lines (`time,level`) or plain sequences;
  0-100 values are scaled to 0-20. Named presets overwrite same-name entries;
  unnamed ones are capped at 24.
- **New**: Lovelace card `buttplug-pattern-editor` (vanilla JS, no build) —
  tap/drag grid editor with play/save/import buttons driving the media player
  and the import service (see `lovelace/README.md`).

## 0.6.0

- **New**: pattern playback as a native **media player** entity — play /
  pause / stop, intensity as a volume slider, progress bar while a sequence
  runs, next/previous preset, and a media browser listing saved presets and
  built-in modes («Обзор мультимедиа» in the media card). Sliders, select
  and player stay in sync through shared pattern listeners.

## 0.5.1

- **Fix (critical, names)**: entity names were still falling back to the
  device name on HA 2026.x. The real lookup key is
  `component.lovense_wevibe.entity.<platform_domain>.<translation_key>.name`
  (platform domain: number/sensor/button/select/binary_sensor/switch/text),
  confirmed against the installed HA source and verified with HA's own
  `recursive_flatten`. The entity sections of en/ru translations are now
  nested per platform (the flat legacy form is kept for older HA).
  Regression tests + a real-HA preflight check were added.

## 0.5.0

- **New**: pattern preset library — «Save preset» button stores the current
  sequence (auto-named Preset N, persisted in `.storage` across restarts),
  a «Preset pattern» select loads it back, and the new «Random preset»
  pattern mode cycles randomly through the saved presets.
- **New**: `lovense_wevibe.vibrate_for` entity service — fixed level vibration with
  an automatic stop after N minutes (sleep-safety timer).
- **New**: battery sensor is always available, keeps the last known value
  while the toy is off and restores it after HA restarts (charge tracking).
- **Fix (critical)**: entity names now resolve on HA 2026.x — the entity
  translations are duplicated under the domain key
  (`component.lovense_wevibe.entity.buttplug.<key>.name`) which current HA expects;
  the flat form is kept for older versions.
- **Fix (critical)**: number entities were unavailable because the restore
  API was renamed — migrated to `async_get_last_state()`.
- **Fix**: the pattern-sequence text entity could become unavailable with an
  empty sequence (real HA enforces a minimum length) — it now shows `0`.

## 0.4.2

- **Fix**: static sliders and patterns are now mutually exclusive — moving a
  slider cancels the running pattern (and the «Pattern mode» select flips to
  Off); starting a pattern cancels one-shot service patterns.
- **Fix**: Stop / Power off reset every slider to 0 (pattern parameters to
  their defaults) through stop listeners; works even when the device is
  already unreachable.
- **Fix**: disabling a pattern-output switch now stops that output
  immediately (full off) and resets its slider, not just for future patterns.
- **Fix**: sliders show sane defaults right away (0; rotation no longer sits
  at −20; pattern params 10/1 s/50 %), so cards show values instead of dashes
  after restarts.
- **Fix**: entry titles are stripped of stray whitespace (`lvsEdge ` → `lvsEdge`).

## 0.4.1

- **New**: custom patterns — text entity «Pattern sequence» (e.g. `5,0,10`)
  plus a «Custom» pattern mode that loops the sequence with the usual
  speed/smoothness settings and per-output switches.
- **New**: number sliders/pattern parameters restore their last values after
  an HA restart (RestoreEntity).

## 0.4.0

- **New**: entity names are localized (RU/EN) via translation keys — sliders,
  sensors, buttons, selects (incl. option states) and switches.
- **New**: number sliders/pattern parameters show their current value in
  entity cards (`native_value`), no more dashes after the first change.
- **New**: the generated pattern loop drives every wave-capable output —
  vibration, rotation, constriction (Max air pump), oscillation — scaled to
  each feature's own range.
- **New**: switch platform — per-output toggles («Vibration in pattern»,
  «Rotation in pattern», «Air in pattern», «Oscillation in pattern») to
  customize which outputs a pattern engages.

## 0.3.5

- **New**: single-characteristic UART compatibility — devices whose GATT
  service and characteristic share one UUID (LVS-Gateway-style bridges, used
  to control MuSE/LoveSpouse toys via BLE advertisement rebroadcast) now
  connect and receive GATT-acked writes. After connecting to such a gateway,
  the usual Lovense slider/preset/pattern entities drive the attached toys.

## 0.3.4

- **Fix**: Lovense discovery now also matches advertisements that carry only
  GATT service UUIDs (union of the advertised list and the tx/rx map) — the
  same set Intiface matches on. This covers older devices (e.g. Max) that do
  not advertise a name or manufacturer data. Manifest gains 41
  `service_uuid` matchers; after the first connect, the resolved service UUID
  is added to the device's reconnect matchers.

## 0.3.3

- **New**: the generated patterns now also drive the rotation output on
  devices that have one (Nora, Ridge, Velvo...): a phase-shifted sine wave
  smoothly swings the direction between clockwise/counter-clockwise, capped
  by the «Maximum level» option.

## 0.3.2

- **New**: per-device «Maximum level» option (options flow): caps sliders
  (symmetric for rotation), the pattern generator's intensity, the
  `vibrate_pattern` service and Buttplug-server commands. Applies on entry
  reload after saving the option.
- **New**: Russian localization (config flow, options flow, services).
- **New**: integration branding images (icon/logo + @2x), generated by
  `tools/generate_icons.py`.

## 0.3.1

- **Fix**: entry unload no longer crashes
  (`TypeError: a coroutine was expected, got [None, None, None]`) — each
  advertisement-callback cleanup is registered with `async_on_unload`
  individually instead of through a lambda returning a list.
- **Fix**: Lovense Preset select now only appears on models documented for it
  (Lush, Hush, Ambi, Domi, Edge, Osci); others (e.g. Nora) answered `ER;`.
- Config flow «no devices found» now shows how many connectable BLE devices
  HA sees and their names — helps diagnose toys that are not advertising.

## 0.3.0

- **New**: connectivity binary sensor «Connected» (always available, so
  automations can trigger on it turning off).
- **New**: generated pattern engine — select «Pattern mode»
  (Off/Wave/Pulse/Ramp/Random) + numbers «Pattern intensity», «Pattern speed»,
  «Pattern smoothness» (0-100%, плавность переходов). Pure logic in
  `patterns.py`, the device layer ticks it and writes levels to feature 0.

## 0.2.6

- **Fix**: platform setup reads runtime data from `hass.data[DATA_KEY]` (the
  key used by `async_setup_entry`); after the DATA_KEY refactor the platforms
  still read `hass.data[DOMAIN]`, which broke all four platforms
  («Failed to set up the buttplug number/sensor/button/select platform»).
  Regression tests now exercise every platform's `async_setup_entry`.

## 0.2.5

- **Fix**: service map handling for bleak 3.x, where
  `BleakGATTServiceCollection.services` is keyed by int handles, not UUIDs
  (crashed with `TypeError: expected string or bytes-like object, got 'int'`
  after a successful connection). Resolution now uses `get_service(uuid)` and
  a value-based `.uuid` search; UUID enumeration reads values instead of keys.
- Connections now go through `bleak_retry_connector.establish_connection`
  (the HA-recommended path): transient connect failures (proxy slots, stale
  caches) are retried, and the wrapper warning disappears.
- New brands: WeVibe 8-bit (13 models) and WeVibe Chorus/Sync 2 (3 models).

## 0.2.4

- **New brand**: WeVibe 8-bit (Melt, Moxie, Vector, Wand, Bond, Nelson,
  Nova 2, Jive 2...) — 13 models, 8-bit speed packets (`speed+3` per motor +
  status byte), same GATT service, no init exchange (port of `wevibe8bit.rs`).

## 0.2.3

- **Fix**: GATT service resolution now uses fresh discovery (`get_services()`)
  instead of the client's cached service list, so stale caches (bleak 3.x /
  ESPHome proxy) cannot hide the Lovense UART service.
- **Fix**: Lovense 3rd-generation variable service UUIDs are resolved by pattern
  (`XY300001-002Z-4bd4-bbd5-a6920e4c5653` → tx/rx derived), covering firmware
  variants missing from the device-config table (STPIHKAL recommendation).
- Service discovery is retried once after a short pause — freshly connected
  devices behind proxies occasionally deliver their service list late.
- Service discovery handles both bleak eras: <= 2.x `get_services()` and
  3.x (no get_services, discovery inside connect(), `services` property that
  may raise before discovery) — verified against installed bleak 3.1.0.
- `ButtplugCoordinator` passes `config_entry` explicitly to
  `DataUpdateCoordinator` (HA 2026.x made it a keyword-only recommended
  parameter; omitting it logs a deprecation warning).
- On failure the log now lists every discovered GATT service UUID
  («no lovense UART service found; discovered services: [...]»).

## 0.2.2

- **Fix**: entity-service registration no longer imports `async_register_entity_service`
  at module level (removed from `helpers.entity_platform` in HA 2025.5+). Registration
  now happens in the sensor platform context through the `EntityPlatform` API with a
  fallback for older HA. This fixes «Invalid handler specified» when adding the
  integration on recent HA.
- Version-sensitive annotation imports (`ConfigFlowResult`, `BluetoothServiceInfoBleak`)
  moved under `TYPE_CHECKING`; flow class renamed to the standard `ConfigFlow`.
- Added `tools/preflight.py` — imports every module (plus runtime checks) against the
  running HA; verified clean against real Home Assistant 2026.11.2 (Python 3.14).
- CI: added an `import-check` job installing the real `homeassistant` package.
- Device command history (last 50 GATT exchanges) included in diagnostics.

## 0.2.0

- Multi-brand architecture: `ButtplugProtocol` interface, brand modules `lovense/`
  and `wevibe/`, brand-agnostic `ButtplugDevice` connection layer.
- WeVibe support: 16 models, binary nibble-packed protocol, GATT-ack writes,
  name-based identification (port of `wevibe.rs`).
- Config flow stores the detected brand; manifest includes WeVibe name matchers;
  entity platforms adapt to protocol capabilities (no battery/power-off for WeVibe).
- Generator generalized to `tools/extract_device_configs.py` → `device_configs.py`.

## 0.1.0

- Initial Lovense integration: discovery, DeviceType identification, all actuator
  variants (single/dual/max/rotate/mply), strokers with FSetSite movement loop,
  battery/model/firmware sensors, stop/power-off buttons, Preset select,
  `vibrate_pattern` entity service, keepalive + reconnect, diagnostics.
