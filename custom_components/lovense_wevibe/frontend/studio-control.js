// The studio's control screen: "Simple" (each channel by hand) and "Patterns"
// (a player with favourites, playlists and the library). It reads the toy's
// entities from hass.states and changes them with the usual entity actions,
// so it always agrees with every dashboard. Which entity plays which role
// comes from the lovense_wevibe/toy WebSocket command; favourites and
// playlists are per Home Assistant user (lovense_wevibe/user/*).

import { CATEGORY_COLORS, DOMAIN, escapeHtml, kindOf, sampler, trackColor } from "./studio-model.js";
import { createSelect } from "./studio-select.js";
import { confirmDialog, openDialog } from "./studio-dialogs.js";
import { haptic, previewSvg } from "./studio-theme.js";

const ICONS = {
  play: "M8,5.14V19.14L19,12.14L8,5.14Z",
  pause: "M14,19H18V5H14M6,19H10V5H6V19Z",
  next: "M16,18H18V6H16M6,18L14.5,12L6,6V18Z",
  previous: "M6,18V6H8V18H6M9.5,12L18,6V18L9.5,12Z",
  shuffle:
    "M14.83,13.41L13.42,14.82L16.55,17.95L14.5,20H20V14.5L17.96,16.54L14.83,13.41M14.5,4L16.54,6.04L4,18.59L5.41,20L17.96,7.46L20,9.5V4M10.59,9.17L5.41,4L4,5.41L9.17,10.58L10.59,9.17Z",
  repeat: "M17,17H7V14L3,18L7,22V19H19V13H17M7,7H17V10L21,6L17,2V5H5V11H7V7Z",
  repeat_one: "M13,15V9H12L10,10V11H11.5V15M17,17H7V14L3,18L7,22V19H19V13H17M7,7H17V10L21,6L17,2V5H5V11H7V7Z",
  stop: "M18,18H6V6H18V18Z",
  timer: "M12,20A8,8 0 0,0 20,12A8,8 0 0,0 12,4A8,8 0 0,0 4,12A8,8 0 0,0 12,20M12,2A10,10 0 0,1 22,12A10,10 0 0,1 12,22C6.47,22 2,17.5 2,12A10,10 0 0,1 12,2M12.5,7V12.25L17,14.92L16.25,16.15L11,13V7H12.5Z",
  edit: "M20.71,7.04C21.1,6.65 21.1,6 20.71,5.63L18.37,3.29C18,2.9 17.35,2.9 16.96,3.29L15.12,5.12L18.87,8.87M3,17.25V21H6.75L17.81,9.93L14.06,6.18L3,17.25Z",
  grid: "M3,11H11V3H3M3,21H11V13H3M13,21H21V13H13M13,3V11H21V3",
  heart: "M12,21.35L10.55,20.03C5.4,15.36 2,12.27 2,8.5C2,5.41 4.42,3 7.5,3C9.24,3 10.91,3.81 12,5.08C13.09,3.81 14.76,3 16.5,3C19.58,3 22,5.41 22,8.5C22,12.27 18.6,15.36 13.45,20.03L12,21.35Z",
  heart_outline:
    "M12.1,18.55L12,18.65L11.89,18.55C7.14,14.24 4,11.39 4,8.5C4,6.5 5.5,5 7.5,5C9.04,5 10.54,6 11.07,7.36H12.93C13.46,6 14.96,5 16.5,5C18.5,5 20,6.5 20,8.5C20,11.39 16.86,14.24 12.1,18.55M16.5,3C14.76,3 13.09,3.81 12,5.08C10.91,3.81 9.24,3 7.5,3C4.42,3 2,5.41 2,8.5C2,12.27 5.4,15.36 10.55,20.03L12,21.35L13.45,20.03C18.6,15.36 22,12.27 22,8.5C22,5.41 19.58,3 16.5,3Z",
  playlist_add: "M14,10H3V12H14V10M14,6H3V8H14V6M18,14V10H16V14H12V16H16V20H18V16H22V14H18M3,16H10V14H3V16Z",
  close: "M19,6.41L17.59,5L12,10.59L6.41,5L5,6.41L10.59,12L5,17.59L6.41,19L12,13.41L17.59,19L19,17.59L13.41,12L19,6.41Z",
  open: "M14,3V5H17.59L7.76,14.83L9.17,16.24L19,6.41V10H21V3M19,19H5V5H12V3H5C3.89,3 3,3.9 3,5V19A2,2 0 0,0 5,21H19A2,2 0 0,0 21,19V12H19V19Z",
  copy: "M19,21H8V7H19M19,5H8A2,2 0 0,0 6,7V21A2,2 0 0,0 8,23H19A2,2 0 0,0 21,21V7A2,2 0 0,0 19,5M16,1H4A2,2 0 0,0 2,3V17H4V3H16V1Z",
  more: "M12,16A2,2 0 0,1 14,18A2,2 0 0,1 12,20A2,2 0 0,1 10,18A2,2 0 0,1 12,16M12,10A2,2 0 0,1 14,12A2,2 0 0,1 12,14A2,2 0 0,1 10,12A2,2 0 0,1 12,10M12,4A2,2 0 0,1 14,6A2,2 0 0,1 12,8A2,2 0 0,1 10,6A2,2 0 0,1 12,4Z",
  back: "M20,11V13H8L13.5,18.5L12.08,19.92L4.16,12L12.08,4.08L13.5,5.5L8,11H20Z",
  playlist: "M15,6H3V8H15V6M15,10H3V12H15V10M3,16H11V14H3V16M17,6V14.18C16.69,14.07 16.35,14 16,14A3,3 0 0,0 13,17A3,3 0 0,0 16,20A3,3 0 0,0 19,17V8H22V6H17Z",
  delete: "M19,4H15.5L14.5,3H9.5L8.5,4H5V6H19M6,19A2,2 0 0,0 8,21H16A2,2 0 0,0 18,19V7H6V19Z",
  chip: "M6,4H18V5H21V7H18V9H21V11H18V13H21V15H18V17H21V19H18V20H6V19H3V17H6V15H3V13H6V11H3V9H6V7H3V5H6V4M11,15V18H12V15H11M13,15V18H14V15H13M15,15V18H16V15H15Z",
  upload: "M9,16V10H5L12,3L19,10H15V16H9M5,20V18H19V20H5Z",
  rename: "M14.06,9L15,9.94L5.92,19H5V18.08L14.06,9M17.66,3C17.41,3 17.15,3.1 16.96,3.29L15.13,5.12L18.88,8.87L20.71,7.04C21.1,6.65 21.1,6 20.71,5.63L18.37,3.29C18.17,3.09 17.92,3 17.66,3M14.06,6.19L3,17.25V21H6.75L17.81,9.94L14.06,6.19Z",
};

export function icon(name, size = 24) {
  return `<svg class="icon" width="${size}" height="${size}" viewBox="0 0 24 24" aria-hidden="true"><path d="${ICONS[name]}" fill="currentColor"/></svg>`;
}

export const CONTROL_STYLE = `
.ctl { display: grid; gap: 16px; animation: rise .35s var(--ease) both; }
.ctl .card { margin: 0; border-radius: 24px; padding: 20px; }
.ctl h3 { margin: 0 0 4px; font-size: 16px; font-weight: 500; }
.ctl .sub { color: var(--secondary-text-color); font-size: 13px; }
.ctl-grid { display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); }
.ctl-grid.two { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); align-items: stretch; }
.ctl.offline .live { opacity: .45; pointer-events: none; filter: saturate(.4); transition: opacity .3s, filter .3s; }
.offline-note { display: none; padding: 14px 18px; border-radius: 18px; background: color-mix(in srgb, var(--accent-a) 12%, var(--card-background-color)); }
.ctl.offline .offline-note { display: block; animation: pop .3s var(--ease); }
/* hero with the jelly orb */
.hero { display: flex; align-items: center; gap: 20px; background: linear-gradient(135deg, color-mix(in srgb, var(--accent-a) 22%, var(--card-background-color)), color-mix(in srgb, var(--accent-b) 18%, var(--card-background-color))); }
.orb-wrap { flex: none; touch-action: none; cursor: grab; will-change: transform; -webkit-tap-highlight-color: transparent; user-select: none; -webkit-user-select: none; }
.orb-wrap.held { cursor: grabbing; }
.orb { --level: 0; position: relative; width: 92px; height: 92px; border-radius: 50%; background: radial-gradient(circle at 35% 30%, #fff8, transparent 45%), linear-gradient(135deg, var(--accent-a), var(--accent-b)); box-shadow: 0 0 calc(12px + 36px * var(--level)) color-mix(in srgb, var(--accent-b) 60%, transparent), inset 0 -8px 18px color-mix(in srgb, var(--accent-b) 50%, transparent); transform: scale(calc(.88 + .12 * var(--level))); transition: transform .4s var(--ease), box-shadow .4s; }
.orb::before, .orb::after { content: ""; position: absolute; inset: -6px; border-radius: 50%; border: 2px solid color-mix(in srgb, var(--accent-a) 55%, transparent); opacity: 0; }
.orb.on::before { animation: ring calc(2.6s - 1.6s * var(--level)) ease-out infinite; }
.orb.on::after { animation: ring calc(2.6s - 1.6s * var(--level)) ease-out infinite; animation-delay: calc(1.3s - .8s * var(--level)); }
.orb .orb-value { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; color: white; font-size: 22px; font-weight: 600; text-shadow: 0 1px 6px rgba(0, 0, 0, .25); pointer-events: none; }
@keyframes ring { from { opacity: .8; transform: scale(1); } to { opacity: 0; transform: scale(1.45); } }
.hero-text { flex: 1; min-width: 0; }
.hero-text .name { font-size: 22px; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.quick { display: flex; flex-wrap: wrap; gap: 8px; }
.quick button { border-radius: 999px; padding: 0 16px; background: color-mix(in srgb, var(--card-background-color) 70%, transparent); }
/* sleep timer */
.timer { display: inline-flex; align-items: center; gap: 8px; color: var(--secondary-text-color); font-size: 13px; }
.timer .sel-button { border-radius: 999px; height: 32px; background: transparent; }
.timer.armed { color: var(--primary-text-color); }
.timer.armed .sel-button { border-color: var(--accent-a); background: color-mix(in srgb, var(--accent-a) 12%, transparent); }
.timer .left { font-variant-numeric: tabular-nums; }
.now-foot { display: flex; justify-content: center; }
/* channel cards */
.chan { display: grid; gap: 12px; }
.chan-head { display: flex; align-items: center; gap: 10px; }
.chan-head .dot { width: 12px; height: 12px; box-shadow: 0 0 0 4px color-mix(in srgb, var(--c) 22%, transparent); }
.chan-head .title { flex: 1; font-weight: 500; }
.chan-head .title small { display: block; font-weight: 400; font-size: 12px; color: var(--secondary-text-color); margin-top: 2px; }
.toy-lights { display: grid; gap: 12px; }
.toy-lights .light-row { display: flex; flex-wrap: wrap; gap: 10px 28px; }
.toy-lights .light { display: flex; align-items: center; gap: 12px; }
.toy-extras .extra { flex-wrap: wrap; row-gap: 10px; }
.toy-extras .extra + .extra { padding-top: 12px; border-top: 1px solid var(--divider-color, rgba(0,0,0,.08)); }
.turbo-time { display: flex; gap: 6px; order: 3; flex-basis: 100%; }
.turbo-time button[aria-pressed="true"] { background: var(--accent-a, var(--primary-color)); border-color: transparent; color: #fff; }
.turbo-time button:disabled { opacity: .45; }
.lcolors { display: flex; gap: 8px; }
.lcolor { width: 28px; height: 28px; border-radius: 50%; border: 2px solid var(--card-background-color, #fff); background: var(--sw);
  box-shadow: 0 0 0 1px var(--divider-color, rgba(0,0,0,.15)); cursor: pointer; padding: 0; transition: box-shadow .15s, transform .15s; }
.lcolor[aria-pressed="true"] { box-shadow: 0 0 0 2px var(--sw); transform: scale(1.08); }
.lcolor:disabled { opacity: .45; cursor: default; }
.tog:disabled { opacity: .45; }
.chan-head .value { font-variant-numeric: tabular-nums; color: var(--secondary-text-color); min-width: 48px; text-align: right; }
/* range sliders */
.rng { --c: var(--primary-color); --track: linear-gradient(90deg, var(--c) var(--fill, 0%), var(--secondary-background-color) var(--fill, 0%)); -webkit-appearance: none; appearance: none; width: 100%; height: 30px; padding: 0; margin: 0; border: none; background: transparent; cursor: pointer; box-shadow: none; }
.rng:focus { box-shadow: none; }
.rng::-webkit-slider-runnable-track { height: 12px; border-radius: 999px; background: var(--track); }
.rng::-webkit-slider-thumb { -webkit-appearance: none; width: 28px; height: 28px; margin-top: -8px; border-radius: 50%; background: #fff; border: none; box-shadow: 0 2px 8px rgba(0, 0, 0, .3), 0 0 0 5px color-mix(in srgb, var(--c) 30%, transparent); transition: transform .3s var(--spring), box-shadow .2s; }
.rng:active::-webkit-slider-thumb, .rng:focus-visible::-webkit-slider-thumb { transform: scale(1.18); box-shadow: 0 3px 12px rgba(0, 0, 0, .35), 0 0 0 9px color-mix(in srgb, var(--c) 26%, transparent); }
.rng::-moz-range-track { height: 12px; border-radius: 999px; background: var(--track); }
.rng::-moz-range-thumb { width: 28px; height: 28px; border-radius: 50%; background: #fff; border: none; box-shadow: 0 2px 8px rgba(0, 0, 0, .3), 0 0 0 5px color-mix(in srgb, var(--c) 30%, transparent); transition: transform .3s var(--spring); }
.rng:active::-moz-range-thumb { transform: scale(1.18); }
.slider-line { display: grid; grid-template-columns: 120px minmax(0, 1fr) 52px; align-items: center; gap: 12px; }
.slider-line > span:first-child:not(.lbl) { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.slider-line > span.lbl { display: grid; gap: 1px; white-space: normal; overflow: visible; line-height: 1.25; }
.slider-line .lbl small { color: var(--secondary-text-color); font-size: 11px; }
.slider-line:has(.lbl) { grid-template-columns: 160px minmax(0, 1fr) 52px; }
.slider-line .value { text-align: right; font-variant-numeric: tabular-nums; color: var(--secondary-text-color); }
.slider-line .value.bump { animation: bump .35s var(--spring); }
@keyframes bump { 40% { transform: scale(1.18); color: var(--primary-text-color); } }
.settings { display: grid; gap: 14px; align-content: start; }
.settings .divider { height: 1px; margin: 8px 0 2px; background: var(--divider-color); border: none; }
.settings .channels { display: grid; gap: 18px; }
/* toggles */
.tog { --c: var(--primary-color); position: relative; width: 52px; height: 30px; padding: 0; border-radius: 999px; border: none; background: var(--secondary-background-color); box-shadow: inset 0 0 0 1px var(--divider-color); transition: background-color .25s; flex: none; }
.tog::after { content: ""; position: absolute; top: 3px; left: 3px; width: 24px; height: 24px; border-radius: 50%; background: #fff; box-shadow: 0 1px 4px rgba(0, 0, 0, .3); transition: transform .4s var(--spring), width .2s; }
.tog:active::after { width: 30px; }
.tog[aria-checked="true"] { background: var(--c); box-shadow: none; }
.tog[aria-checked="true"]::after { transform: translateX(22px); }
.tog[aria-checked="true"]:active::after { transform: translateX(16px); }
.tog:hover:not(:disabled) { background: color-mix(in srgb, var(--c) 30%, var(--secondary-background-color)); }
.tog[aria-checked="true"]:hover:not(:disabled) { background: color-mix(in srgb, var(--c) 85%, black); }
/* now playing */
.now { position: relative; display: grid; gap: 14px; overflow: hidden; align-content: start; }
.now-art { position: relative; height: 120px; border-radius: 18px; background: var(--secondary-background-color); overflow: hidden; }
.now-art svg { width: 100%; height: 100%; display: block; }
.now-art .playhead { stroke: #fff; stroke-width: 2; filter: drop-shadow(0 0 6px rgba(255, 255, 255, .8)); }
.now-art .art-curve { fill: none; stroke-width: 2.2; stroke-linecap: round; opacity: .9; }
/* one dash per wave period (dash + gap = 360): the loop has no seam */
.now-art .idle-wave { fill: none; stroke: color-mix(in srgb, var(--accent-a) 45%, transparent); stroke-width: 3; stroke-linecap: round; stroke-dasharray: 70 290; animation: idle-flow 3.6s linear infinite; }
.now-art .idle-wave.back { stroke: color-mix(in srgb, var(--accent-b) 25%, transparent); stroke-width: 2; stroke-dasharray: none; animation: none; }
@keyframes idle-flow { to { stroke-dashoffset: -360; } }
.now-clear { position: absolute; top: 28px; right: 28px; z-index: 1; width: 34px; height: 34px; padding: 0; border: none; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center; background: color-mix(in srgb, var(--card-background-color) 80%, transparent); color: var(--secondary-text-color); backdrop-filter: blur(4px); opacity: 0; transform: scale(.8); transition: opacity .2s, transform .3s var(--spring); pointer-events: none; }
.now.has-media .now-clear { opacity: 1; transform: none; pointer-events: auto; }
.now-title { font-size: 20px; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.queue-name { display: inline-flex; align-items: center; gap: 4px; color: var(--accent-a); }
.queue-name:empty { display: none; }
.progress { display: grid; grid-template-columns: 44px 1fr 44px; align-items: center; gap: 10px; font-size: 12px; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
.progress .bar { height: 6px; border-radius: 999px; background: var(--secondary-background-color); overflow: hidden; }
.progress .bar i { display: block; height: 100%; width: 0; border-radius: inherit; background: linear-gradient(90deg, var(--accent-a), var(--accent-b)); }
.transport { display: flex; align-items: center; justify-content: center; gap: 14px; }
.transport button { width: 48px; height: 48px; padding: 0; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center; border: none; background: transparent; color: var(--primary-text-color); transition: transform .35s var(--spring), background-color .2s; }
.transport button:active:not(:disabled) { transform: scale(.86); }
.transport button.toggled { color: var(--primary-color); background: color-mix(in srgb, var(--primary-color) 12%, transparent); }
.transport button.big { width: 68px; height: 68px; color: white; background: linear-gradient(135deg, var(--accent-a), var(--accent-b)); box-shadow: 0 6px 20px color-mix(in srgb, var(--accent-b) 45%, transparent); }
.transport button.big:hover:not(:disabled) { filter: brightness(1.08); background: linear-gradient(135deg, var(--accent-a), var(--accent-b)); }
/* library: favourites, playlists, everything */
.libcard { display: flex; flex-direction: column; min-height: 0; }
/* side by side the library takes the player's height and scrolls inside */
@media (min-width: 901px) { .ctl-grid.two .libcard { contain: size; min-height: 420px; } .ctl-grid.two .lib { max-height: none; } }
.lib-tabs { display: flex; gap: 4px; padding: 4px; border-radius: 999px; background: var(--secondary-background-color); margin-bottom: 10px; }
.lib-tabs button { flex: 1; height: 34px; border: none; border-radius: 999px; background: transparent; color: var(--secondary-text-color); display: inline-flex; align-items: center; justify-content: center; gap: 6px; transition: background-color .25s, color .25s, transform .3s var(--spring); }
.lib-tabs button.on { background: var(--card-background-color); color: var(--primary-text-color); box-shadow: 0 1px 4px rgba(0, 0, 0, .15); font-weight: 500; }
.lib-tabs .count { font-size: 11px; color: var(--secondary-text-color); }
.lib-tabs { container-type: inline-size; }
.lib-tabs.four button { min-width: 0; }
.lib-tabs .lbl { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
/* four tabs in a narrow column: the others shrink to their icons */
@container (max-width: 460px) { .lib-tabs.four button:not(.on) .lbl { display: none; } .lib-tabs.four button.on { flex: 0 0 auto; padding: 0 14px; } }
.prog-row { cursor: default; }
.upload .bar { height: 8px; border-radius: 999px; background: var(--secondary-background-color); overflow: hidden; margin: 8px 0 10px; }
.upload .bar i { display: block; height: 100%; width: 0; border-radius: inherit; background: linear-gradient(90deg, var(--accent-a, var(--primary-color)), var(--accent-b, var(--accent-a))); transition: width .4s var(--ease, ease); }
.lib-tools { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin: 0 0 10px; }
.lib-tools .search { flex: 1; min-width: 140px; margin: 0; }
.lib-tools .grow { flex: 1; }
.lib-tools button { border-radius: 999px; display: inline-flex; align-items: center; gap: 6px; }
.lib-tools .title { flex: 1; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.chips { display: flex; gap: 6px; flex-wrap: wrap; }
.chips button { border-radius: 999px; height: 30px; padding: 0 10px; font-size: 13px; }
.chips button.on { background: var(--primary-color); color: var(--text-primary-color, white); border-color: var(--primary-color); }
.lib { display: grid; grid-template-columns: minmax(0, 1fr); gap: 2px; align-content: start; flex: 1; min-height: 120px; max-height: 380px; overflow-y: auto; scrollbar-width: thin; padding-right: 2px; }
.lib-row { display: flex; align-items: center; gap: 10px; padding: 4px 6px 4px 10px; min-height: 46px; border-radius: 14px; cursor: pointer; transition: background-color .15s, transform .25s var(--spring); }
.lib-row:hover { background: var(--secondary-background-color); }
.lib-row:active { transform: scale(.98); }
.lib-row.current { background: color-mix(in srgb, var(--row-color) 16%, transparent); }
.lib-row .thumb { flex: none; border-radius: 6px; background: color-mix(in srgb, var(--row-color) 8%, transparent); }
.lib-row .name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.lib-row .len { color: var(--secondary-text-color); font-size: 12px; font-variant-numeric: tabular-nums; }
.row-btn { flex: none; width: 32px; height: 32px; padding: 0; border-radius: 50%; border: none; background: transparent; display: inline-flex; align-items: center; justify-content: center; color: var(--secondary-text-color); transition: transform .35s var(--spring), color .2s; }
.row-btn:hover:not(:disabled) { background: color-mix(in srgb, var(--primary-text-color) 8%, transparent); }
.row-btn.fav { color: #E0457B; }
.row-btn.pop { animation: heart .45s var(--spring); }
.lib-row.leaving { opacity: 0; transform: translateX(24px); transition: opacity .25s, transform .25s var(--ease); }
@keyframes heart { 30% { transform: scale(1.35); } 60% { transform: scale(.9); } }
.lib-empty { padding: 28px 12px; text-align: center; color: var(--secondary-text-color); line-height: 1.6; }
.lib-empty .big-icon { color: color-mix(in srgb, var(--accent-a) 55%, transparent); margin-bottom: 4px; }
.lib-empty .big-icon.heart { color: color-mix(in srgb, #E0457B 60%, transparent); }
button svg, .row-btn svg { pointer-events: none; }
.eq { display: inline-flex; align-items: flex-end; gap: 2px; width: 14px; height: 14px; flex: none; }
.eq i { width: 3px; background: var(--row-color); border-radius: 2px; animation: eq 1s ease-in-out infinite; }
.eq i:nth-child(2) { animation-delay: -.3s; } .eq i:nth-child(3) { animation-delay: -.6s; }
.paused .eq i { animation-play-state: paused; }
@keyframes eq { 0%, 100% { height: 25%; } 50% { height: 100%; } }
.pl-row .pl-icon { flex: none; width: 40px; height: 40px; border-radius: 12px; display: inline-flex; align-items: center; justify-content: center; color: white; background: linear-gradient(135deg, var(--accent-a), var(--accent-b)); }
.pl-row .sub { font-size: 12px; }
.chan-line { grid-template-columns: auto 110px minmax(0, 1fr) 52px; }
.add-list { display: grid; gap: 6px; margin-top: 4px; }
.add-list button { display: flex; align-items: center; gap: 10px; justify-content: flex-start; height: 44px; border-radius: 14px; text-align: left; }
@media (max-width: 900px) { .ctl-grid.two { grid-template-columns: minmax(0, 1fr); } }
@media (max-width: 640px) {
  .ctl .card { padding: 16px; border-radius: 20px; }
  .slider-line, .slider-line:has(.lbl) { grid-template-columns: 112px minmax(0, 1fr) 44px; gap: 10px; }
  .chan-line { grid-template-columns: auto minmax(0, 1fr) 44px; }
  .chan-line .chan-name { display: none; }
  .hero { flex-wrap: wrap; gap: 14px; }
  .orb { width: 68px; height: 68px; }
  .orb .orb-value { font-size: 18px; }
  .hero-text { flex: 1 1 150px; }
  .hero-text .sub { display: none; }
  .quick { display: grid; grid-template-columns: repeat(4, 1fr); flex-basis: 100%; margin-top: 0; }
  .quick button { padding: 0 6px; }
  .lib { max-height: none; }
  .lib-row { gap: 6px; padding-left: 6px; }
  .lib-row .thumb { width: 40px; }
  .row-btn { width: 30px; }
  .now-art { height: 96px; }
  .now-clear { top: 24px; right: 24px; }
  /* phones: what shapes the playing pattern sits under the player, the library below */
  .ctl-grid.two { display: contents; }
  .ctl > .offline-note { order: 0; }
  .ctl .card.now { order: 1; }
  .ctl .card.settings { order: 2; }
  .ctl .card.libcard { order: 3; }
}
`;

/** the Gemini's LED colours, in the toy's order */
const LIGHT_COLORS = { red: "#E5484D", green: "#30A46C", blue: "#3E63DD" };

/** A program (digits 0-9) as a thumbnail line in the preview alphabet. */
const PREVIEW_ALPHABET = "0123456789abcdefghijklmnopqrstuv";
export function programPreview(digits, points = 48) {
  if (!digits) return "0".repeat(points);
  let out = "";
  for (let i = 0; i < points; i++) {
    const from = Math.floor((i * digits.length) / points);
    const to = Math.max(from + 1, Math.floor(((i + 1) * digits.length) / points));
    let peak = 0;
    for (let j = from; j < to && j < digits.length; j++) peak = Math.max(peak, Number(digits[j]) || 0);
    out += PREVIEW_ALPHABET[Math.round((peak / 9) * 31)];
  }
  return out;
}

/** A program as a library pattern: one vibration track, a step per digit. */
export function programPattern(digits, name, stepMs = 100) {
  const frames = [];
  for (let i = 0; i < digits.length; i++) {
    if (i && digits[i] === digits[i - 1]) continue;
    frames.push([i * stepMs, Number(digits[i]) / 9, "step"]);
  }
  frames.push([digits.length * stepMs, Number(digits[digits.length - 1] || 0) / 9, "step"]);
  return { format: "lovense_wevibe.pattern", version: 2, name: name.slice(0, 60), loop: true, tracks: { vibrate: frames } };
}

const fmt = (seconds) => {
  if (!Number.isFinite(seconds)) return "–:––";
  const s = Math.max(0, Math.round(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
};

/**
 * A blob of jelly: drag it and it stretches, let go and it wobbles back.
 * A damped spring runs on requestAnimationFrame only while it moves, so an
 * idle orb costs nothing (and every frame is a single CSS transform).
 */
export class Jelly {
  constructor(element, { onStart, onDrag, onEnd } = {}) {
    this.el = element;
    this.o = { onStart, onDrag, onEnd };
    this.s = { x: 1, y: 1, t: 0 }; // scaleX, scaleY, translateY
    this.v = { x: 0, y: 0, t: 0 };
    this.goal = { x: 1, y: 1, t: 0 };
    this.raf = null;
    this.drag = null;
    element.addEventListener("pointerdown", (event) => this.down(event));
    element.addEventListener("pointermove", (event) => this.move(event));
    element.addEventListener("pointerup", (event) => this.up(event));
    element.addEventListener("pointercancel", (event) => this.up(event));
  }

  down(event) {
    event.preventDefault();
    this.el.setPointerCapture(event.pointerId);
    this.el.classList.add("held");
    this.drag = { id: event.pointerId, y: event.clientY, moved: false };
    // a little squish under the finger
    this.goal = { x: 1.05, y: 0.95, t: 0 };
    this.o.onStart?.();
    this.kick();
  }

  move(event) {
    if (!this.drag || event.pointerId !== this.drag.id) return;
    const dy = event.clientY - this.drag.y;
    if (Math.abs(dy) > 4) this.drag.moved = true;
    // up: taller and thinner; down: flatter and wider (volume roughly kept)
    const stretch = Math.max(-0.16, Math.min(0.16, -dy / 260));
    this.goal = { x: 1 - stretch * 0.6, y: 1 + stretch, t: Math.max(-8, Math.min(8, dy * 0.08)) };
    this.o.onDrag?.(dy);
    this.kick();
  }

  up(event) {
    if (!this.drag || event.pointerId !== this.drag.id) return;
    const tapped = !this.drag.moved;
    this.drag = null;
    this.el.classList.remove("held");
    this.goal = { x: 1, y: 1, t: 0 };
    // a tap is a poke: a quick jiggle
    if (tapped) this.poke(-1);
    this.o.onEnd?.(tapped);
    this.kick();
  }

  /** A jiggle: +1 stretches up first (switching on), -1 squashes (switching off). */
  poke(direction) {
    this.v.y += 1.6 * direction;
    this.v.x -= 1.1 * direction;
    this.kick();
  }

  get calm() {
    return !!this.el.getRootNode()?.host?.classList.contains("calm");
  }

  kick() {
    if (this.raf) return;
    if (this.calm) {
      // reduced motion: the orb keeps still
      this.el.style.transform = "";
      return;
    }
    let last = performance.now();
    const step = (now) => {
      const dt = Math.min(0.032, (now - last) / 1000);
      last = now;
      // firm and quick like jelly: a few small fast wobbles, then still
      const stiffness = 620;
      const damping = this.drag ? 40 : 15;
      let busy = false;
      for (const key of ["x", "y", "t"]) {
        const force = (this.goal[key] - this.s[key]) * stiffness - this.v[key] * damping;
        this.v[key] += force * dt;
        this.s[key] += this.v[key] * dt;
        const scale = key === "t" ? 0.05 : 0.0006;
        if (Math.abs(this.v[key]) > scale * 10 || Math.abs(this.goal[key] - this.s[key]) > scale) busy = true;
      }
      this.el.style.transform = `translateY(${this.s.t.toFixed(2)}px) scale(${this.s.x.toFixed(4)}, ${this.s.y.toFixed(4)})`;
      if (busy || this.drag) {
        this.raf = requestAnimationFrame(step);
      } else {
        this.s = { ...this.goal };
        this.v = { x: 0, y: 0, t: 0 };
        this.el.style.transform = "";
        this.raf = null;
      }
    };
    this.raf = requestAnimationFrame(step);
  }

  destroy() {
    cancelAnimationFrame(this.raf);
    this.raf = null;
  }
}

export class ToyControl {
  constructor({ t, ws, hass, toast, fail, library, onEdit, dialogRoot, onLibraryChanged, onCreate }) {
    this.t = t;
    this.ws = ws;
    this.hass = hass; // () => hass
    this.toast = toast;
    this.fail = fail;
    this.library = library; // () => [summaries]
    this.onEdit = onEdit;
    this.dialogRoot = dialogRoot; // () => shadow root for dialogs
    this.onLibraryChanged = onLibraryChanged; // after a rename or delete: reload the list
    this.onCreate = onCreate; // "make your first pattern" → Create mode
    this.toy = null;
    this.map = null;
    this.mode = null;
    this.container = null;
    this.dragging = new Set();
    this.lastOn = {};
    this.throttle = {};
    this.filter = "all";
    this.search = "";
    this.tab = "favorites";
    this.openPlaylist = null;
    this.user = { favorites: [], playlists: [] };
    this.art = { id: undefined, pattern: null };
    // programs kept by the toy itself (its button plays them): list loads on demand
    this.programs = { device: null, list: null, loading: false, error: null };
    this.head = null;
    this.raf = null;
  }

  // -- data -------------------------------------------------------------------------

  async setToy(toy) {
    this.toy = toy;
    this.map = null;
    this.programs = { device: null, list: null, loading: false, error: null };
    if (this.tab === "toy" && !toy?.programs) this.tab = "all";
    this.art = { id: undefined, pattern: null }; // another toy, another player
    if (!toy) return;
    try {
      this.map = await this.ws("toy", { device_id: toy.device_id });
    } catch (err) {
      this.fail(err);
    }
  }

  async loadUser() {
    try {
      this.user = await this.ws("user/get");
    } catch (err) {
      console.warn("Pattern Studio: favourites", err);
    }
    // start on everything when there are no favourites yet
    if (this.tab === "favorites" && !this.user.favorites.length && !this.tabChosen) this.tab = "all";
  }

  st(id) {
    return id ? this.hass()?.states?.[id] : undefined;
  }

  ent(role) {
    return this.map?.entities?.[role];
  }

  call(domain, service, data) {
    return this.hass()
      .callService(domain, service, data)
      .catch((err) => this.fail(err));
  }

  get connected() {
    return this.st(this.ent("connected"))?.state === "on";
  }

  setNumber(entity, value, final = false) {
    // a smooth drag sends at most ~7 updates a second, the release always lands
    const now = performance.now();
    if (!final && now - (this.throttle[entity] || 0) < 150) return;
    this.throttle[entity] = now;
    this.call("number", "set_value", { entity_id: entity, value: Number(value) });
  }

  outputLabel(output) {
    const count = (this.map?.outputs || []).filter((o) => o.kind === output.kind).length;
    return `${this.t(`track_${output.kind}`)}${count > 1 ? ` ${output.index + 1}` : ""}`;
  }

  outputTrack(output) {
    return output.index ? `${output.kind}:${output.index}` : output.kind;
  }

  /** "3 patterns" with the right Russian plural. */
  count(n) {
    const tail = n % 100;
    const last = n % 10;
    const form = tail > 10 && tail < 20 ? "many" : last === 1 ? "one" : last >= 2 && last <= 4 ? "few" : "many";
    return this.t(`patterns_${form}`, { n });
  }

  item(id) {
    return this.library().find((entry) => entry.id === id);
  }

  // -- rendering --------------------------------------------------------------------

  async render(container, mode) {
    this.container = container;
    this.mode = mode;
    cancelAnimationFrame(this.raf);
    this.jelly?.destroy();
    if (!this.toy || !this.map) {
      container.innerHTML = `<div class="ctl"><div class="card"><div class="sub">${escapeHtml(this.t(this.toy ? "connecting_hint" : "no_toys_hint"))}</div></div></div>`;
      return;
    }
    if (mode === "patterns" && !this.userLoaded) {
      this.userLoaded = true;
      await this.loadUser();
      if (this.container !== container || this.mode !== mode) return;
    }
    container.innerHTML = mode === "simple" ? this.simpleHtml() : this.patternsHtml();
    this.mountTimer(container.querySelector(".timer-slot"));
    this.bind(container);
    if (mode === "simple") this.mountJelly(container.querySelector(".orb-wrap"));
    this.head = null;
    this.update();
    if (mode === "patterns") {
      // a fresh page has an empty picture: draw what is known (update() only
      // draws when the pattern changes)
      this.drawArt();
      this.renderLibrary();
      this.tick();
    }
  }

  slider(entity, { color, label, signed = false, unit = "%" } = {}) {
    const state = this.st(entity);
    const min = Number(state?.attributes?.min ?? 0);
    const max = Number(state?.attributes?.max ?? 100);
    const step = Number(state?.attributes?.step ?? 1);
    return `<input class="rng" type="range" data-entity="${escapeHtml(entity)}" data-signed="${signed}" data-unit="${unit}" min="${min}" max="${max}" step="${step}" aria-label="${escapeHtml(label || "")}" style="--c:${color || "var(--primary-color)"}">`;
  }

  simpleHtml() {
    const t = this.t;
    const outputs = (this.map.outputs || []).filter((o) => o.level);
    const cards = outputs
      .map((output) => {
        const color = trackColor(this.outputTrack(output));
        const signed = output.range[0] < 0;
        return `<div class="card chan live" style="--c:${color}">
          <div class="chan-head"><span class="dot" style="background:${color}"></span><span class="title">${escapeHtml(this.outputLabel(output))}</span>
            <span class="value" data-value="${escapeHtml(output.level)}"></span>
            <button class="tog" role="switch" data-toggle-level="${escapeHtml(output.level)}" data-signed="${signed}" aria-label="${escapeHtml(this.outputLabel(output))}" style="--c:${color}"></button>
          </div>
          ${this.slider(output.level, { color, label: this.outputLabel(output), signed })}
        </div>`;
      })
      .join("");
    return `<div class="ctl">
      <div class="card hero">
        <div class="orb-wrap live" title="${escapeHtml(t("orb_hint"))}"><div class="orb"><span class="orb-value"></span></div></div>
        <div class="hero-text">
          <div class="name">${escapeHtml(this.toy.name)}</div>
          <div class="sub">${escapeHtml(t("orb_hint"))}</div>
          <div class="timer-slot" style="margin-top:8px"></div>
        </div>
        <div class="quick live">
          ${["off", "soft", "medium", "strong"].map((q) => `<button class="small" data-quick="${q}">${escapeHtml(t(`quick_${q}`))}</button>`).join("")}
        </div>
      </div>
      <div class="offline-note">${escapeHtml(t("connecting_hint"))}</div>
      <div class="ctl-grid">${cards}</div>
      ${this.extrasHtml()}
      ${this.lightsHtml()}
    </div>`;
  }

  /** What a toy can do besides moving: the Spinel's heating and turbo. "Stop all" ends both. */
  extrasHtml() {
    const heat = this.ent("heating");
    const turbo = this.ent("turbo");
    const time = this.ent("turbo_time");
    if (!heat && !turbo) return "";
    const t = this.t;
    const row = (id, key, color, extra = "") => `<div class="chan-head extra">
        <span class="title">${escapeHtml(t(key))}<small>${escapeHtml(t(`${key}_hint`))}</small></span>${extra}
        <button class="tog" role="switch" data-switch="${escapeHtml(id)}" style="--c: ${color}" aria-label="${escapeHtml(t(key))}"></button></div>`;
    const times = time
      ? `<div class="chips turbo-time" role="group" aria-label="${escapeHtml(t("turbo_time"))}">${["15", "30", "45", "60"]
          .map((s) => `<button data-pick="${escapeHtml(time)}" data-option="${s}">${s} ${escapeHtml(t("seconds"))}</button>`)
          .join("")}</div>`
      : "";
    return `<div class="card toy-lights toy-extras">
      ${heat ? row(heat, "heating", "#E8833A") : ""}
      ${turbo ? row(turbo, "turbo", "#E5484D", times) : ""}
    </div>`;
  }

  /** The toy's own lights (indicator LED, Domi ring, Gemini colour), as in the vendor's app. */
  lightsHtml() {
    const lights = ["indicator", "ring"].map((key) => [key, this.ent(`light_${key}`)]).filter(([, id]) => id);
    const color = this.ent("light_color");
    if (!lights.length && !color) return "";
    const t = this.t;
    const swatches = color
      ? `<div class="light"><span>${escapeHtml(t("light_color"))}</span><div class="lcolors">${Object.entries(LIGHT_COLORS)
          .map(([option, css]) => `<button class="lcolor" data-pick="${escapeHtml(color)}" data-option="${option}" style="--sw: ${css}" aria-label="${escapeHtml(t(`color_${option}`))}" title="${escapeHtml(t(`color_${option}`))}"></button>`)
          .join("")}</div></div>`
      : "";
    return `<div class="card toy-lights">
      <div class="chan-head"><span class="title">${escapeHtml(t("lights"))}<small>${escapeHtml(t("lights_hint"))}</small></span></div>
      <div class="light-row">${lights
        .map(([key, id]) => `<div class="light"><span>${escapeHtml(t(`light_${key}`))}</span><button class="tog" role="switch" data-switch="${escapeHtml(id)}" style="--c: var(--accent-a, var(--primary-color))" aria-label="${escapeHtml(t(`light_${key}`))}"></button></div>`)
        .join("")}${swatches}</div>
    </div>`;
  }

  patternsHtml() {
    const t = this.t;
    const player = this.ent("pattern_player");
    const kinds = [...new Map((this.map.outputs || []).filter((o) => o.enabled || o.power).map((o) => [o.kind, o])).values()];
    const settings = [
      ["pattern_intensity", "intensity"],
      ["pattern_tempo", "tempo"],
      ["pattern_smoothness", "smoothness"],
    ]
      .filter(([role]) => this.ent(role))
      .map(
        ([role, label]) =>
          `<div class="slider-line"><span class="lbl">${escapeHtml(t(label))}<small>${escapeHtml(t(`${label}_hint`))}</small></span>${this.slider(this.ent(role), { label: t(label) })}<span class="value" data-value="${escapeHtml(this.ent(role))}"></span></div>`
      )
      .join("");
    const channels = kinds.length
      ? `<hr class="divider"><div><h3>${escapeHtml(t("channels"))}</h3><div class="sub">${escapeHtml(t("channels_hint"))}</div></div>
        <div class="channels">${kinds
          .map((output) => {
            const color = trackColor(output.kind);
            return `<div class="slider-line chan-line">
              ${output.enabled ? `<button class="tog" role="switch" data-switch="${escapeHtml(output.enabled)}" style="--c:${color}" title="${escapeHtml(t(`track_${output.kind}`))}" aria-label="${escapeHtml(t(`track_${output.kind}`))}"></button>` : "<span></span>"}
              <span class="chan-name"><span class="dot" style="display:inline-block;background:${color};margin-right:6px"></span>${escapeHtml(t(`track_${output.kind}`))}</span>
              ${output.power ? `${this.slider(output.power, { color, label: t(`track_${output.kind}`) })}<span class="value" data-value="${escapeHtml(output.power)}"></span>` : "<span></span><span></span>"}
            </div>`;
          })
          .join("")}</div>`
      : "";
    return `<div class="ctl">
      <div class="offline-note">${escapeHtml(t("connecting_hint"))}</div>
      <div class="ctl-grid two">
        <div class="card now live">
          <button class="now-clear" data-media="clear" title="${escapeHtml(t("clear_player"))}" aria-label="${escapeHtml(t("clear_player"))}">${icon("close", 18)}</button>
          <div class="now-art"><svg viewBox="0 0 600 120" preserveAspectRatio="none"></svg></div>
          <div><div class="sub"><span data-now-label>${escapeHtml(t("now_playing"))}</span> <span class="queue-name"></span></div><div class="now-title" data-title></div></div>
          <div class="progress"><span data-pos>0:00</span><div class="bar"><i></i></div><span data-dur>–:––</span></div>
          <div class="transport">
            <button data-media="shuffle" title="${escapeHtml(t("shuffle"))}">${icon("shuffle")}</button>
            <button data-media="previous" title="${escapeHtml(t("previous"))}">${icon("previous", 30)}</button>
            <button class="big" data-media="play_pause" title="${escapeHtml(t("play"))}">${icon("play", 34)}</button>
            <button data-media="next" title="${escapeHtml(t("next"))}">${icon("next", 30)}</button>
            <button data-media="repeat" title="${escapeHtml(t("repeat"))}">${icon("repeat")}</button>
          </div>
          <div class="now-foot timer-slot"></div>
        </div>
        <div class="card libcard">
          <div class="lib-tabs" role="tablist"></div>
          <div class="lib-tools"></div>
          <div class="lib"></div>
        </div>
      </div>
      <div class="card live settings">
        ${settings}
        ${player ? `<div class="slider-line"><span class="lbl">${escapeHtml(t("volume"))}<small>${escapeHtml(t("volume_hint"))}</small></span><input class="rng" type="range" data-volume="${escapeHtml(player)}" min="0" max="100" step="1" aria-label="${escapeHtml(t("volume"))}"><span class="value" data-volume-value></span></div>` : ""}
        ${channels}
      </div>
    </div>`;
  }

  // -- library: favourites, playlists, everything ------------------------------------

  rowHtml(item, { context = "all", index = 0 } = {}) {
    const playing = this.st(this.ent("pattern_player"));
    const current = item.id === playing?.attributes?.media_content_id;
    const color = CATEGORY_COLORS[item.category] || CATEGORY_COLORS.pack;
    const favorite = this.user.favorites.includes(item.id);
    const t = this.t;
    return `<div class="lib-row ${current ? "current" : ""} ${playing?.state === "paused" ? "paused" : ""}" data-play="${escapeHtml(item.id)}" data-context="${context}" style="--row-color:${color}">
      ${current ? `<span class="eq"><i></i><i></i><i></i></span>` : ""}
      ${previewSvg(item.preview, { width: 56, height: 26, colors: trackColor })}
      <span class="name">${escapeHtml(item.name)}</span>
      <span class="len">${fmt((item.duration_ms || 0) / 1000)}</span>
      <button class="row-btn ${favorite ? "fav" : ""}" data-fav="${escapeHtml(item.id)}" title="${escapeHtml(t(favorite ? "unfavorite" : "favorite"))}" aria-pressed="${favorite}">${icon(favorite ? "heart" : "heart_outline", 20)}</button>
      ${context === "playlist" ? `<button class="row-btn" data-unlist="${index}" title="${escapeHtml(t("playlist_remove"))}">${icon("close", 18)}</button>` : ""}
      <button class="row-btn" data-more="${escapeHtml(item.id)}" title="${escapeHtml(t("more"))}" aria-label="${escapeHtml(t("more"))}">${icon("more", 20)}</button>
    </div>`;
  }

  renderLibrary() {
    const root = this.container;
    const list = root?.querySelector(".lib");
    if (!list) return;
    const t = this.t;
    const playing = this.st(this.ent("pattern_player"));
    this.libraryKey = `${playing?.attributes?.media_content_id}|${playing?.state}|${this.tab === "toy" && this.connected}`;
    const favorites = this.user.favorites.map((id) => this.item(id)).filter(Boolean);
    const tabs = root.querySelector(".lib-tabs");
    tabs.classList.toggle("four", !!this.toy?.programs);
    tabs.innerHTML = [
      ["favorites", "heart", t("favorites"), favorites.length ? ` <span class="count">${favorites.length}</span>` : ""],
      ["playlists", "playlist", t("playlists"), ""],
      ["all", "grid", t("all_patterns"), ""],
      ...(this.toy?.programs ? [["toy", "chip", t("on_toy"), ""]] : []),
    ]
      .map(
        ([tab, glyph, label, extra]) =>
          `<button role="tab" data-tab="${tab}" class="${this.tab === tab ? "on" : ""}" aria-selected="${this.tab === tab}" title="${escapeHtml(label)}">${icon(glyph, 16)}<span class="lbl">${escapeHtml(label)}</span>${extra}</button>`
      )
      .join("");
    const tools = root.querySelector(".lib-tools");
    if (this.tab === "favorites") {
      tools.innerHTML = favorites.length
        ? `<span class="grow"></span><button class="small" data-play-all="favorites">${icon("play", 16)}${escapeHtml(t("play_all"))}</button>`
        : "";
      list.innerHTML = favorites.length
        ? favorites.map((item) => this.rowHtml(item, { context: "favorites" })).join("")
        : `<div class="lib-empty"><div class="big-icon heart">${icon("heart", 36)}</div>${escapeHtml(t("favorites_empty"))}</div>`;
    } else if (this.tab === "playlists") {
      const playlist = this.user.playlists.find((p) => p.id === this.openPlaylist);
      if (playlist) {
        const items = playlist.items.map((id) => this.item(id)).filter(Boolean);
        tools.innerHTML = `<button class="row-btn" data-close-playlist title="${escapeHtml(t("back"))}">${icon("back", 20)}</button>
          <span class="title">${escapeHtml(playlist.name)}</span>
          <button class="row-btn" data-rename="${escapeHtml(playlist.id)}" title="${escapeHtml(t("playlist_rename"))}">${icon("rename", 18)}</button>
          <button class="row-btn" data-drop="${escapeHtml(playlist.id)}" title="${escapeHtml(t("playlist_delete"))}">${icon("delete", 18)}</button>
          ${items.length ? `<button class="small" data-play-all="${escapeHtml(playlist.id)}">${icon("play", 16)}${escapeHtml(t("play_all"))}</button>` : ""}`;
        list.innerHTML = items.length
          ? items.map((item, index) => this.rowHtml(item, { context: "playlist", index })).join("")
          : `<div class="lib-empty"><div class="big-icon">${icon("playlist", 36)}</div>${escapeHtml(t("playlist_empty"))}</div>`;
      } else {
        // the empty state carries its own button: one is enough
        tools.innerHTML = this.user.playlists.length ? `<span class="grow"></span><button class="small" data-new-playlist>+ ${escapeHtml(t("playlist_new"))}</button>` : "";
        list.innerHTML = this.user.playlists.length
          ? this.user.playlists
              .map(
                (p) => `<div class="lib-row pl-row" data-open-playlist="${escapeHtml(p.id)}" style="--row-color:var(--accent-a)">
                  <span class="pl-icon">${icon("playlist", 20)}</span>
                  <span class="name">${escapeHtml(p.name)}<div class="sub">${escapeHtml(this.count(p.items.length))}</div></span>
                  ${p.items.length ? `<button class="row-btn" data-play-all="${escapeHtml(p.id)}" title="${escapeHtml(t("play_all"))}">${icon("play", 22)}</button>` : ""}
                </div>`
              )
              .join("")
          : `<div class="lib-empty"><div class="big-icon">${icon("playlist", 36)}</div>${escapeHtml(t("playlists_empty"))}<div style="margin-top:12px"><button class="small" data-new-playlist>+ ${escapeHtml(t("playlist_new"))}</button></div></div>`;
      }
    } else if (this.tab === "toy") {
      this.renderPrograms(tools, list);
    } else {
      if (!tools.querySelector(".lib-search")) {
        const chips = ["all", "user", "generated", "pack"]
          .map((c) => `<button class="small ${this.filter === c ? "on" : ""}" data-filter="${c}">${escapeHtml(t(c === "all" ? "all" : `category_${c}`))}</button>`)
          .join("");
        tools.innerHTML = `<input class="search lib-search" type="search" placeholder="${escapeHtml(t("search"))}" value="${escapeHtml(this.search)}"><div class="chips">${chips}</div>`;
      }
      const query = this.search.toLowerCase();
      const items = this.library().filter(
        (item) => (this.filter === "all" || item.category === this.filter) && (!query || item.name.toLowerCase().includes(query))
      );
      if (items.length) list.innerHTML = items.map((item) => this.rowHtml(item)).join("");
      else if (this.filter === "user" && !query) {
        list.innerHTML = `<div class="lib-empty"><div class="big-icon">${icon("edit", 34)}</div>${escapeHtml(t("mine_empty"))}<div style="margin-top:12px"><button class="small" data-go-create>${escapeHtml(t("mine_create"))}</button></div></div>`;
      } else list.innerHTML = `<div class="lib-empty"><div class="big-icon">${icon("grid", 34)}</div>${escapeHtml(t("nothing_found"))}</div>`;
    }
  }

  // -- programs kept by the toy -------------------------------------------------------

  /** The "On the toy" tab: what the toy's own button plays. */
  renderPrograms(tools, list) {
    const t = this.t;
    const state = this.programs;
    const id = this.toy?.device_id;
    tools.innerHTML = `<span class="sub grow">${escapeHtml(t("on_toy_hint"))}</span>`;
    if (!this.connected) {
      list.innerHTML = `<div class="lib-empty"><div class="big-icon">${icon("chip", 34)}</div>${escapeHtml(t("on_toy_offline"))}</div>`;
      return;
    }
    if (state.device !== id) {
      this.loadPrograms();
      list.innerHTML = `<div class="lib-empty"><div class="big-icon">${icon("chip", 34)}</div>${escapeHtml(t("on_toy_loading"))}</div>`;
      return;
    }
    if (state.error) {
      list.innerHTML = `<div class="lib-empty"><div class="big-icon">${icon("chip", 34)}</div>${escapeHtml(state.error)}<div style="margin-top:12px"><button class="small" data-programs-reload>${escapeHtml(t("retry"))}</button></div></div>`;
      return;
    }
    if (!state.list) return;
    list.innerHTML = state.list.length
      ? state.list
          .map(
            (program) => `<div class="lib-row prog-row" style="--row-color:var(--accent-a)">
              ${previewSvg({ vibrate: programPreview(program.digits) }, { width: 56, height: 26, colors: trackColor })}
              <span class="name">${escapeHtml(t("program_n", { n: program.index + 1 }))}</span>
              <span class="len">${fmt(program.digits.length * (state.step_ms || 100) / 1000)}</span>
              <button class="row-btn" data-program="${program.index}" title="${escapeHtml(t("more"))}" aria-label="${escapeHtml(t("more"))}">${icon("more", 20)}</button>
            </div>`
          )
          .join("")
      : `<div class="lib-empty"><div class="big-icon">${icon("chip", 34)}</div>${escapeHtml(t("on_toy_empty"))}</div>`;
  }

  async loadPrograms() {
    const id = this.toy?.device_id;
    if (!id || this.programs.loading) return;
    this.programs = { ...this.programs, loading: true };
    let next;
    try {
      const result = await this.ws("programs/list", { device_id: id });
      next = { device: id, list: result.programs, step_ms: result.step_ms, slots: result.slots, loading: false, error: null };
    } catch (err) {
      next = { device: id, list: null, loading: false, error: err?.message || String(err) };
    }
    if (this.toy?.device_id !== id) return; // another toy by now
    this.programs = next;
    if (this.tab === "toy") this.renderLibrary();
  }

  /** A program's actions: keep a copy in "Mine", or remove it from the toy. */
  async programMenu(index) {
    const t = this.t;
    const program = this.programs.list?.find((p) => p.index === index);
    if (!program) return;
    const name = t("program_n", { n: index + 1 });
    const { action } = await openDialog(this.dialogRoot(), {
      title: name,
      content: `<div class="add-list">
        <button data-choose="copy">${icon("copy", 20)}<span>${escapeHtml(t("program_copy"))}</span></button>
        <button data-choose="delete" style="color:var(--error-color, #db4437)">${icon("delete", 20)}<span>${escapeHtml(t("program_delete"))}</span></button>
      </div>`,
      actions: [{ id: "cancel", label: t("cancel") }],
      onOpen: (dialog, close) => {
        dialog.querySelector(".add-list").addEventListener("click", (event) => {
          const button = event.target.closest("[data-choose]");
          if (button) close(button.dataset.choose);
        });
      },
    });
    if (action === "copy") {
      try {
        await this.ws("patterns/save", { pattern: programPattern(program.digits, `${this.toy.name} · ${name}`, this.programs.step_ms || 100) });
        this.toast(t("copy_saved"));
        this.onLibraryChanged?.();
      } catch (err) {
        this.fail(err);
      }
    } else if (action === "delete") {
      const ok = await confirmDialog(this.dialogRoot(), {
        title: t("program_delete_title", { name }),
        text: t("program_delete_text"),
        confirm: t("delete"),
        cancel: t("cancel"),
        danger: true,
      });
      if (!ok) return;
      try {
        await this.ws("programs/delete", { device_id: this.toy.device_id, index });
        haptic([6, 30, 6]);
      } catch (err) {
        this.fail(err);
      }
      this.programs = { ...this.programs, device: null };
      this.renderLibrary();
    }
  }

  /** Write a library pattern to the toy, with the upload's progress. */
  async uploadToToy(id) {
    const t = this.t;
    const item = this.item(id);
    const toy = this.toy;
    if (!item || !toy) return;
    const ok = await confirmDialog(this.dialogRoot(), {
      title: t("to_toy_title", { name: item.name }),
      text: t("to_toy_text", { toy: toy.name }),
      confirm: t("to_toy"),
      cancel: t("cancel"),
    });
    if (!ok) return;
    let unsubscribe = null;
    let finish;
    const finished = new Promise((resolve) => (finish = resolve));
    const dialog = openDialog(this.dialogRoot(), {
      title: t("to_toy_progress", { name: item.name }),
      content: `<div class="upload"><div class="bar"><i></i></div><div class="sub" data-upload-text>${escapeHtml(t("to_toy_starting"))}</div></div>`,
      actions: [{ id: "cancel", label: t("to_toy_hide") }],
      onOpen: (element, close) => finished.then((result) => result === "done" && close("done")),
    });
    const root = this.dialogRoot();
    const paint = (share, text) => {
      const bar = root.querySelector(".upload .bar i");
      if (bar) bar.style.width = `${Math.round(share * 100)}%`;
      const label = root.querySelector("[data-upload-text]");
      if (label && text) label.textContent = text;
    };
    try {
      unsubscribe = await this.hass().connection.subscribeMessage(
        (event) => {
          if (event.total) {
            const left = Math.ceil(((event.total - event.done) * 500) / 1000);
            paint(event.done / event.total, t("to_toy_left", { seconds: left }));
          } else if (event.slot !== undefined) {
            paint(1);
            haptic([6, 40, 10]);
            this.toast(t("to_toy_done", { n: event.slot + 1, toy: toy.name }));
            this.programs = { ...this.programs, device: null };
            if (this.tab === "toy") this.renderLibrary();
            unsubscribe?.();
            finish("done");
          } else if (event.error) {
            paint(0, t(`to_toy_${event.error}`));
            unsubscribe?.();
            finish("error");
          }
        },
        { type: `${DOMAIN}/programs/upload`, device_id: toy.device_id, pattern_id: id }
      );
    } catch (err) {
      paint(0, err?.message || String(err));
      finish("error");
    }
    await dialog;
  }

  async setFavorite(id, favorite) {
    // show it at once, without redrawing the list; the server answer confirms
    this.user.favorites = favorite ? [id, ...this.user.favorites.filter((x) => x !== id)] : this.user.favorites.filter((x) => x !== id);
    this.paintFavorite(id, favorite);
    try {
      this.user = await this.ws("user/favorite", { pattern_id: id, favorite });
    } catch (err) {
      this.fail(err);
    }
  }

  /** Hearts, the tab's counter, and in Favourites the row itself (it slides away). */
  paintFavorite(id, favorite) {
    const root = this.container;
    if (!root) return;
    root.querySelectorAll(`[data-fav="${CSS.escape(id)}"]`).forEach((button) => {
      button.classList.toggle("fav", favorite);
      button.setAttribute("aria-pressed", String(favorite));
      button.title = this.t(favorite ? "unfavorite" : "favorite");
      button.innerHTML = icon(favorite ? "heart" : "heart_outline", 20);
      button.classList.remove("pop");
      void button.offsetWidth;
      button.classList.add("pop");
    });
    const count = this.user.favorites.length;
    const tab = root.querySelector('[data-tab="favorites"] .count');
    if (tab) tab.textContent = count || "";
    else if (count) root.querySelector('[data-tab="favorites"]')?.insertAdjacentHTML("beforeend", ` <span class="count">${count}</span>`);
    if (this.tab === "favorites" && !favorite) {
      const row = root.querySelector(`.lib-row[data-play="${CSS.escape(id)}"]`);
      if (!row) return;
      row.classList.add("leaving");
      setTimeout(() => {
        row.remove();
        if (!this.user.favorites.length) this.renderLibrary();
      }, 260);
    }
  }

  async savePlaylist(playlist) {
    try {
      const result = await this.ws("user/playlist_save", {
        ...(playlist.id ? { playlist_id: playlist.id } : {}),
        name: playlist.name,
        items: playlist.items,
      });
      this.user = { favorites: result.favorites, playlists: result.playlists };
      return result.playlist_id;
    } catch (err) {
      this.fail(err);
      return null;
    }
  }

  async askName(title, value = "", placeholder = null) {
    const t = this.t;
    let name = "";
    const { action } = await openDialog(this.dialogRoot(), {
      title,
      content: `<input class="pl-name" maxlength="60" value="${escapeHtml(value)}" placeholder="${escapeHtml(placeholder || t("playlist_name"))}">`,
      actions: [
        { id: "cancel", label: t("cancel") },
        { id: "ok", label: t("save"), kind: "primary" },
      ],
      onOpen: (dialog, close) => {
        dialog.querySelector(".pl-name").addEventListener("keydown", (event) => {
          if (event.key === "Enter") dialog.querySelector('[data-action="ok"]').click();
        });
      },
      validate: (dialog) => {
        name = dialog.querySelector(".pl-name").value.trim();
        return name ? "" : placeholder || t("playlist_name");
      },
    });
    return action === "ok" ? name : null;
  }

  async addToPlaylist(id) {
    const t = this.t;
    const item = this.item(id);
    const lists = this.user.playlists;
    const { action } = await openDialog(this.dialogRoot(), {
      title: t("playlist_add_title", { name: item?.name || "" }),
      content: `<div class="add-list">${lists
        .map(
          (p) =>
            `<button data-choose="${escapeHtml(p.id)}" ${p.items.includes(id) ? "disabled" : ""}>${icon("playlist", 20)}<span>${escapeHtml(p.name)}</span><span class="sub" style="margin-left:auto">${escapeHtml(this.count(p.items.length))}</span></button>`
        )
        .join("")}<button data-choose="new">+ ${escapeHtml(t("playlist_new"))}</button></div>`,
      actions: [{ id: "cancel", label: t("cancel") }],
      onOpen: (dialog, close) => {
        dialog.querySelector(".add-list").addEventListener("click", (event) => {
          const button = event.target.closest("[data-choose]");
          if (button) close(button.dataset.choose);
        });
      },
    });
    if (!action || action === "cancel") return;
    if (action === "new") {
      const name = await this.askName(t("playlist_new"));
      if (!name) return;
      await this.savePlaylist({ name, items: [id] });
    } else {
      const playlist = lists.find((p) => p.id === action);
      if (!playlist) return;
      await this.savePlaylist({ ...playlist, items: [...playlist.items, id] });
    }
    haptic();
    this.toast(t("playlist_added"));
    this.renderLibrary();
  }

  /** A pattern's actions: playlist, editor, rename and delete (own patterns). */
  async moreMenu(id) {
    const t = this.t;
    const item = this.item(id);
    if (!item) return;
    const actions = [
      ["add", "playlist_add", t("playlist_add")],
      ["edit", "open", t("open_in_editor")],
      ...(this.toy?.programs ? [["to_toy", "upload", t("to_toy")]] : []),
      ...(item.editable
        ? [
            ["rename", "rename", t("rename")],
            ["delete", "delete", t("delete")],
          ]
        : [["copy", "copy", t("save_copy")]]),
    ];
    const { action } = await openDialog(this.dialogRoot(), {
      title: item.name,
      content: `<div class="add-list">${actions
        .map(([key, glyph, label]) => `<button data-choose="${key}" ${key === "delete" ? 'style="color:var(--error-color, #db4437)"' : ""}>${icon(glyph, 20)}<span>${escapeHtml(label)}</span></button>`)
        .join("")}</div>`,
      actions: [{ id: "cancel", label: t("cancel") }],
      onOpen: (dialog, close) => {
        dialog.querySelector(".add-list").addEventListener("click", (event) => {
          const button = event.target.closest("[data-choose]");
          if (button) close(button.dataset.choose);
        });
      },
    });
    if (action === "add") await this.addToPlaylist(id);
    else if (action === "edit") this.onEdit?.(id);
    else if (action === "to_toy") await this.uploadToToy(id);
    else if (action === "rename") await this.renamePattern(id);
    else if (action === "copy") await this.copyPattern(id);
    else if (action === "delete") await this.deletePattern(id);
  }

  async renamePattern(id) {
    const item = this.item(id);
    const name = item && (await this.askName(this.t("rename"), item.name, this.t("name")));
    if (!name || name === item.name) return;
    try {
      const renamed = await this.ws("patterns/rename", { pattern_id: id, name });
      item.name = renamed.name;
      this.onLibraryChanged?.();
      this.renderLibrary();
    } catch (err) {
      this.fail(err);
    }
  }

  /** Built-ins cannot be renamed or changed: a copy in "Mine" can. */
  async copyPattern(id) {
    const item = this.item(id);
    const name = item && (await this.askName(this.t("save_copy"), `${item.name} (${this.t("copy_suffix")})`, this.t("name")));
    if (!name) return;
    try {
      const { pattern } = await this.ws("patterns/get", { pattern_id: id });
      await this.ws("patterns/save", { pattern: { ...pattern, name } });
      this.toast(this.t("copy_saved"));
      this.onLibraryChanged?.();
    } catch (err) {
      this.fail(err);
    }
  }

  async deletePattern(id) {
    const t = this.t;
    const item = this.item(id);
    if (!item) return;
    const ok = await confirmDialog(this.dialogRoot(), {
      title: t("delete_title", { name: item.name }),
      text: t("delete_text"),
      confirm: t("delete"),
      cancel: t("cancel"),
      danger: true,
    });
    if (!ok) return;
    try {
      await this.ws("patterns/delete", { pattern_id: id });
      this.toast(t("deleted"));
      this.onLibraryChanged?.();
    } catch (err) {
      this.fail(err);
    }
  }

  playQueue(ids, startId, name) {
    if (!ids.length) return;
    haptic();
    this.ws("patterns/play_queue", {
      device_id: this.toy.device_id,
      ids,
      ...(startId ? { start_id: startId } : {}),
      ...(name ? { name } : {}),
    }).catch((err) => this.fail(err));
  }

  async libraryClick(event, el, player) {
    const t = this.t;
    if (el.dataset.tab) {
      this.tab = el.dataset.tab;
      this.tabChosen = true;
      this.openPlaylist = null;
      haptic(5);
      this.container.querySelector(".lib-tools").innerHTML = "";
      this.renderLibrary();
    } else if (el.dataset.fav) {
      event.stopPropagation();
      const favorite = !this.user.favorites.includes(el.dataset.fav);
      haptic(favorite ? [6, 40, 10] : 6);
      await this.setFavorite(el.dataset.fav, favorite);
    } else if (el.dataset.more) {
      event.stopPropagation();
      await this.moreMenu(el.dataset.more);
    } else if (el.dataset.program !== undefined) {
      event.stopPropagation();
      await this.programMenu(Number(el.dataset.program));
    } else if (el.dataset.programsReload !== undefined) {
      this.programs = { ...this.programs, device: null, error: null };
      this.renderLibrary();
    } else if (el.dataset.unlist) {
      event.stopPropagation();
      const playlist = this.user.playlists.find((p) => p.id === this.openPlaylist);
      if (!playlist) return;
      const items = playlist.items.filter((id) => this.item(id));
      items.splice(Number(el.dataset.unlist), 1);
      await this.savePlaylist({ ...playlist, items });
      this.renderLibrary();
    } else if (el.dataset.playAll) {
      event.stopPropagation();
      if (el.dataset.playAll === "favorites") this.playQueue(this.user.favorites, null, t("favorites"));
      else {
        const playlist = this.user.playlists.find((p) => p.id === el.dataset.playAll);
        if (playlist) this.playQueue(playlist.items, null, playlist.name);
      }
    } else if (el.dataset.goCreate !== undefined) {
      this.onCreate?.();
    } else if (el.dataset.newPlaylist !== undefined) {
      const name = await this.askName(t("playlist_new"));
      if (!name) return;
      this.openPlaylist = await this.savePlaylist({ name, items: [] });
      this.renderLibrary();
    } else if (el.dataset.openPlaylist) {
      this.openPlaylist = el.dataset.openPlaylist;
      this.renderLibrary();
    } else if (el.dataset.closePlaylist !== undefined) {
      this.openPlaylist = null;
      this.renderLibrary();
    } else if (el.dataset.rename) {
      const playlist = this.user.playlists.find((p) => p.id === el.dataset.rename);
      const name = playlist && (await this.askName(t("playlist_rename"), playlist.name));
      if (!name) return;
      await this.savePlaylist({ ...playlist, name });
      this.renderLibrary();
    } else if (el.dataset.drop) {
      const playlist = this.user.playlists.find((p) => p.id === el.dataset.drop);
      if (!playlist) return;
      const ok = await confirmDialog(this.dialogRoot(), {
        title: t("playlist_delete_title", { name: playlist.name }),
        text: t("playlist_delete_text"),
        confirm: t("delete"),
        cancel: t("cancel"),
        danger: true,
      });
      if (!ok) return;
      try {
        this.user = await this.ws("user/playlist_delete", { playlist_id: playlist.id });
      } catch (err) {
        this.fail(err);
      }
      this.openPlaylist = null;
      this.renderLibrary();
    } else if (el.dataset.play && player) {
      haptic();
      const context = el.dataset.context;
      if (context === "favorites") this.playQueue(this.user.favorites, el.dataset.play, t("favorites"));
      else if (context === "playlist") {
        const playlist = this.user.playlists.find((p) => p.id === this.openPlaylist);
        if (playlist) this.playQueue(playlist.items, el.dataset.play, playlist.name);
      } else this.call("media_player", "play_media", { entity_id: player, media_content_id: el.dataset.play, media_content_type: "music" });
    } else if (el.dataset.filter) {
      this.filter = el.dataset.filter;
      this.container.querySelectorAll("[data-filter]").forEach((b) => b.classList.toggle("on", b === el));
      this.renderLibrary();
    }
  }

  // -- interaction ------------------------------------------------------------------

  /** The orb: drag up or down to set every channel at once. */
  mountJelly(wrap) {
    if (!wrap) return;
    const levels = () => (this.map.outputs || []).filter((o) => o.level);
    let start = 0;
    let lastTick = -1;
    this.jelly = new Jelly(wrap, {
      onStart: () => {
        start = this.currentShare();
        haptic(6);
      },
      onDrag: (dy) => {
        const share = Math.max(0, Math.min(1, start - dy / 160));
        this.masterShare = share;
        const tick = Math.round(share * 10);
        if (tick !== lastTick) {
          lastTick = tick;
          haptic(4);
        }
        wrap.querySelector(".orb-value").textContent = `${Math.round(share * 100)}%`;
        for (const output of levels()) {
          this.dragging.add(output.level);
          this.setNumber(output.level, this.levelFor(output, share));
        }
      },
      onEnd: (tapped) => {
        if (!tapped && this.masterShare !== undefined) {
          for (const output of levels()) this.setNumber(output.level, this.levelFor(output, this.masterShare), true);
        }
        this.masterShare = undefined;
        setTimeout(() => levels().forEach((o) => this.dragging.delete(o.level)), 400);
      },
    });
  }

  /** A share (0..1) as this output's level; rotation keeps its direction. */
  levelFor(output, share) {
    const state = this.st(output.level);
    const max = Number(state?.attributes?.max ?? output.range[1]);
    const sign = output.range[0] < 0 && Number(state?.state) < 0 ? -1 : 1;
    return sign * Math.round(max * share);
  }

  currentShare() {
    const shares = (this.map.outputs || [])
      .filter((o) => o.level)
      .map((o) => {
        const state = this.st(o.level);
        const max = Number(state?.attributes?.max) || 1;
        return Math.abs(Number(state?.state) || 0) / max;
      });
    return shares.length ? Math.max(...shares) : 0;
  }

  bind(container) {
    // the container outlives a render: drop the previous render's listeners,
    // or every click would run once per render (a pile of dialogs)
    this.listeners?.abort();
    this.listeners = new AbortController();
    const signal = this.listeners.signal;
    container.addEventListener("input", (event) => {
      const target = event.target;
      if (target.dataset.entity) {
        this.dragging.add(target.dataset.entity);
        this.paintSlider(target, true);
        this.setNumber(target.dataset.entity, target.value);
      } else if (target.dataset.volume) {
        this.dragging.add("volume");
        this.paintSlider(target, true);
      } else if (target.classList.contains("lib-search")) {
        this.search = target.value;
        this.renderLibrary();
      }
    }, { signal });
    container.addEventListener("change", (event) => {
      const target = event.target;
      if (target.dataset.entity) {
        this.setNumber(target.dataset.entity, target.value, true);
        setTimeout(() => this.dragging.delete(target.dataset.entity), 400);
      } else if (target.dataset.volume) {
        this.call("media_player", "volume_set", { entity_id: target.dataset.volume, volume_level: Number(target.value) / 100 });
        setTimeout(() => this.dragging.delete("volume"), 400);
      }
    }, { signal });
    container.addEventListener("click", (event) => {
      const el = event.target.closest("button, .lib-row");
      if (!el) return;
      const player = this.ent("pattern_player");
      if (el.closest(".libcard")) {
        this.libraryClick(event, el, player);
        return;
      }
      if (el.dataset.toggleLevel) {
        const entity = el.dataset.toggleLevel;
        const state = this.st(entity);
        const value = Number(state?.state) || 0;
        haptic(value ? 6 : [6, 30, 6]);
        if (value) {
          this.lastOn[entity] = value;
          this.call("number", "set_value", { entity_id: entity, value: 0 });
        } else {
          const max = Number(state?.attributes?.max ?? 20);
          this.call("number", "set_value", { entity_id: entity, value: this.lastOn[entity] || Math.round(max / 2) });
        }
      } else if (el.dataset.switch) {
        const on = this.st(el.dataset.switch)?.state === "on";
        haptic(6);
        this.call("switch", on ? "turn_off" : "turn_on", { entity_id: el.dataset.switch });
      } else if (el.dataset.pick) {
        haptic(6);
        this.call("select", "select_option", { entity_id: el.dataset.pick, option: el.dataset.option });
      } else if (el.dataset.quick) {
        const share = { off: 0, soft: 0.25, medium: 0.5, strong: 1 }[el.dataset.quick];
        haptic(share ? Math.round(6 + share * 14) : 6);
        // stronger: the orb stretches up; weaker or off: it squashes
        const before = this.currentShare();
        if (share !== before) this.jelly?.poke(share > before ? 1 : -1);
        for (const output of this.map.outputs || []) {
          if (output.level) this.call("number", "set_value", { entity_id: output.level, value: this.levelFor(output, share) });
        }
      } else if (el.dataset.media && player) {
        const state = this.st(player);
        haptic(6);
        const service = {
          play_pause: "media_play_pause",
          next: "media_next_track",
          previous: "media_previous_track",
          clear: "clear_playlist",
        }[el.dataset.media];
        if (service) this.call("media_player", service, { entity_id: player });
        if (el.dataset.media === "shuffle") this.call("media_player", "shuffle_set", { entity_id: player, shuffle: !state?.attributes?.shuffle });
        if (el.dataset.media === "repeat") {
          const order = ["off", "all", "one"];
          const next = order[(order.indexOf(state?.attributes?.repeat || "off") + 1) % order.length];
          this.call("media_player", "repeat_set", { entity_id: player, repeat: next });
        }
      }
    }, { signal });
  }

  /** Sleep timer: a dropdown of durations; once armed its button counts down. */
  mountTimer(slot) {
    if (!slot || !this.ent("pattern_player")) return;
    const t = this.t;
    const wrap = document.createElement("span");
    wrap.className = "timer live";
    wrap.title = t("timer_hint");
    this.timerSelect = createSelect({
      className: "small",
      ariaLabel: t("sleep_timer"),
      options: [0, 15, 30, 45, 60, 90, 120].map((n) => ({ value: n, label: n ? t("timer_minutes", { n }) : t("timer_off") })),
      value: null,
      onChange: (minutes) => {
        haptic(6);
        this.call(DOMAIN, "sleep_timer", { device_id: this.toy.device_id, minutes });
        this.timerSelect.value = null;
        this.updateTimer();
      },
    });
    wrap.append(this.timerSelect);
    slot.append(wrap);
    this.timerWrap = wrap;
    this.updateTimer();
    clearInterval(this.timerClock);
    this.timerClock = setInterval(() => this.updateTimer(), 1000);
  }

  updateTimer() {
    if (!this.timerWrap?.isConnected) {
      clearInterval(this.timerClock);
      return;
    }
    const ends = this.st(this.ent("pattern_player"))?.attributes?.sleep_timer_ends;
    const remaining = ends ? (new Date(ends).getTime() - Date.now()) / 1000 : 0;
    const armed = remaining > 0;
    this.timerWrap.classList.toggle("armed", armed);
    const text = armed ? this.t("timer_left", { time: fmt(remaining) }) : this.t("sleep_timer");
    const label = this.timerSelect.querySelector(".sel-label");
    const html = `${icon("timer", 16)}<span class="left">${escapeHtml(text)}</span>`;
    if (label.dataset.timer !== html || !label.querySelector(".left")) {
      label.innerHTML = html;
      label.dataset.timer = html;
      label.dataset.html = "";
    }
  }

  paintSlider(input, byHand = false) {
    const min = Number(input.min);
    const max = Number(input.max);
    const value = Number(input.value);
    if (input.dataset.signed === "true" && min < 0) {
      // fill from the centre: left is one direction, right the other
      const mid = 50;
      const at = ((value - min) / (max - min)) * 100;
      const [a, b] = at < mid ? [at, mid] : [mid, at];
      input.style.setProperty(
        "--track",
        `linear-gradient(90deg, var(--secondary-background-color) ${a}%, var(--c) ${a}%, var(--c) ${b}%, var(--secondary-background-color) ${b}%)`
      );
    } else {
      input.style.setProperty("--fill", `${((value - min) / (max - min || 1)) * 100}%`);
    }
    // a tick every tenth of the way while dragging
    if (byHand) {
      const tenth = Math.round(((value - min) / (max - min || 1)) * 10);
      if (input.dataset.tenth !== String(tenth)) {
        if (input.dataset.tenth !== undefined) haptic(3);
        input.dataset.tenth = String(tenth);
      }
    }
    const label = this.container?.querySelector(`[data-value="${CSS.escape(input.dataset.entity || "")}"]`);
    if (label) {
      const text = this.formatValue(input);
      if (byHand && label.textContent !== text) {
        label.classList.remove("bump");
        void label.offsetWidth;
        label.classList.add("bump");
      }
      label.textContent = text;
    }
    if (input.dataset.volume) {
      const v = this.container?.querySelector("[data-volume-value]");
      if (v) v.textContent = `${Math.round(value)}%`;
    }
  }

  formatValue(input) {
    const value = Number(input.value);
    const state = this.st(input.dataset.entity);
    const unit = state?.attributes?.unit_of_measurement;
    if (input.dataset.signed === "true" && value) return `${Math.abs(value)} ${this.t(value < 0 ? "direction_left" : "direction_right")}`;
    return unit ? `${value}${unit === "%" ? "%" : ` ${unit}`}` : `${value}`;
  }

  /** Whether any of this toy's entities changed between two hass objects. */
  touched(previous, next) {
    if (!this.map || !previous) return true;
    return Object.values(this.map.entities || {}).some((id) => previous.states[id] !== next.states[id]);
  }

  /** Bring every control in line with hass.states (called on each hass update). */
  update() {
    const root = this.container;
    if (!root || !this.map) return;
    root.querySelector(".ctl")?.classList.toggle("offline", !this.connected);
    root.querySelectorAll("input.rng[data-entity]").forEach((input) => {
      const state = this.st(input.dataset.entity);
      if (!state || this.dragging.has(input.dataset.entity)) return;
      const value = Number(state.state);
      if (Number.isFinite(value)) input.value = value;
      this.paintSlider(input);
    });
    root.querySelectorAll("[data-toggle-level]").forEach((button) => {
      button.setAttribute("aria-checked", String(Number(this.st(button.dataset.toggleLevel)?.state) !== 0 && this.st(button.dataset.toggleLevel)?.state !== "unavailable"));
    });
    root.querySelectorAll("[data-switch]").forEach((button) => {
      const state = this.st(button.dataset.switch)?.state;
      button.setAttribute("aria-checked", String(state === "on"));
      button.disabled = state !== "on" && state !== "off"; // e.g. a light the toy has not reported yet
    });
    root.querySelectorAll("[data-pick]").forEach((button) => {
      const state = this.st(button.dataset.pick);
      button.setAttribute("aria-pressed", String(state?.state === button.dataset.option));
      button.disabled = !(state?.attributes?.options || []).includes(state?.state);
    });
    // the orb breathes with the strongest output
    const orb = root.querySelector(".orb");
    if (orb) {
      const level = this.currentShare();
      orb.style.setProperty("--level", level.toFixed(2));
      orb.classList.toggle("on", level > 0);
      if (this.masterShare === undefined) orb.querySelector(".orb-value").textContent = `${Math.round(level * 100)}%`;
    }
    const player = this.st(this.ent("pattern_player"));
    if (player && this.mode === "patterns") {
      const playing = player.state === "playing";
      const play = root.querySelector('[data-media="play_pause"]');
      // only when it changes: a click must not lose its target mid-press
      if (play && play.dataset.icon !== (playing ? "pause" : "play")) {
        play.dataset.icon = playing ? "pause" : "play";
        play.innerHTML = icon(playing ? "pause" : "play", 34);
        play.title = this.t(playing ? "pause" : "play");
      }
      root.querySelector('[data-media="shuffle"]')?.classList.toggle("toggled", !!player.attributes.shuffle);
      const repeat = root.querySelector('[data-media="repeat"]');
      if (repeat) {
        repeat.classList.toggle("toggled", (player.attributes.repeat || "off") !== "off");
        const name = player.attributes.repeat === "one" ? "repeat_one" : "repeat";
        if (repeat.dataset.icon !== name) {
          repeat.dataset.icon = name;
          repeat.innerHTML = icon(name);
        }
      }
      // absent when idle: undefined and null are the same "nothing"
      const id = player.attributes.media_content_id ?? null;
      root.querySelector(".now")?.classList.toggle("has-media", !!id);
      const title = root.querySelector("[data-title]");
      if (title) title.textContent = player.attributes.media_title || this.t("nothing_playing");
      const queue = root.querySelector(".queue-name");
      if (queue) queue.textContent = player.attributes.queue_name ? `· ${player.attributes.queue_name}` : "";
      const volume = root.querySelector("input[data-volume]");
      if (volume && !this.dragging.has("volume") && player.attributes.volume_level != null) {
        volume.value = Math.round(player.attributes.volume_level * 100);
        this.paintSlider(volume);
      }
      if (id !== this.art.id) this.loadArt(id);
      const key = `${id}|${player.state}|${this.tab === "toy" && this.connected}`;
      if (key !== this.libraryKey) this.renderLibrary();
    }
  }

  async loadArt(id) {
    this.art = { id, pattern: null };
    this.head = null;
    this.drawArt();
    if (!id || !this.item(id)) return;
    try {
      const result = await this.ws("patterns/get", { pattern_id: id });
      if (this.art.id !== id) return;
      this.art.pattern = result.pattern;
      this.drawArt();
    } catch {
      /* music or follow mode: no pattern to draw */
    }
  }

  drawArt() {
    const svg = this.container?.querySelector(".now-art svg");
    if (!svg) return;
    const pattern = this.art.pattern;
    if (!pattern) {
      // two periods of the same wave (360 wide each) slide by exactly one period per loop
      const wave = "M-360 60 C -270 20, -180 20, -180 60 S -90 100, 0 60 C 90 20, 180 20, 180 60 S 270 100, 360 60 C 450 20, 540 20, 540 60 S 630 100, 720 60";
      // pathLength: each period counts as 360 along the curve, like the dashes
      svg.innerHTML = `<path class="idle-wave back" d="${wave}"/><path class="idle-wave" pathLength="1080" d="${wave}"/>`;
      return;
    }
    const tracks = Object.entries(pattern.tracks);
    const end = Math.max(...tracks.map(([, frames]) => frames[frames.length - 1][0]), 1);
    const toyKinds = new Set((this.map?.outputs || []).map((o) => this.outputTrack(o)));
    svg.innerHTML =
      tracks
        .sort(([a], [b]) => Number(toyKinds.has(a)) - Number(toyKinds.has(b)))
        .map(([track, frames]) => {
          const at = sampler(frames.map(([t, v, i]) => ({ t, v, i: i || "linear" })));
          const signed = kindOf(track) === "rotate";
          let d = "";
          for (let x = 0; x <= 600; x += 3) {
            const v = at((x / 600) * end);
            const y = signed ? 60 - v * 50 : 112 - v * 104;
            d += `${x ? "L" : "M"}${x} ${y.toFixed(1)} `;
          }
          // the toy's own tracks in front, the rest faint
          return `<path class="art-curve" stroke="${trackColor(track)}" style="opacity:${toyKinds.has(track) ? 0.95 : 0.18}" d="${d}"/>`;
        })
        .join("") + `<line class="playhead" x1="-5" y1="0" x2="-5" y2="120"/>`;
  }

  /**
   * The playhead glides: it follows Home Assistant's position (which arrives
   * in steps) with an easing, and jumps only on a seek, a new cycle or a new
   * pattern.
   */
  tick() {
    cancelAnimationFrame(this.raf);
    const step = () => {
      if (!this.container?.isConnected || this.mode !== "patterns") return;
      const player = this.st(this.ent("pattern_player"));
      const attrs = player?.attributes || {};
      const length = Number(attrs.media_duration);
      const known = player?.state === "playing" || player?.state === "paused";
      let target = Number(attrs.media_position);
      if (player?.state === "playing" && attrs.media_position_updated_at) {
        target += (Date.now() - new Date(attrs.media_position_updated_at).getTime()) / 1000;
      }
      const root = this.container;
      if (known && Number.isFinite(target) && length) {
        target %= length;
        if (this.head === null || Math.abs(target - this.head) > Math.min(3, length / 4)) this.head = target;
        else this.head += (target - this.head) * 0.12;
      } else {
        this.head = null;
      }
      const shown = this.head ?? 0;
      root.querySelector("[data-pos]").textContent = this.head === null ? "0:00" : fmt(shown);
      root.querySelector("[data-dur]").textContent = length ? fmt(length) : "–:––";
      root.querySelector(".progress .bar i").style.width = this.head !== null && length ? `${(shown / length) * 100}%` : "0";
      const head = root.querySelector(".now-art .playhead");
      if (head) {
        const x = this.head !== null && length ? (shown / length) * 600 : -5;
        head.setAttribute("x1", x);
        head.setAttribute("x2", x);
      }
      this.raf = requestAnimationFrame(step);
    };
    this.raf = requestAnimationFrame(step);
  }

  destroy() {
    this.listeners?.abort();
    cancelAnimationFrame(this.raf);
    clearInterval(this.timerClock);
    this.jelly?.destroy();
    this.container = null;
  }
}
