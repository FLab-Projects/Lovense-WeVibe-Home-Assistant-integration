// Pattern Studio for the Lovense & WeVibe integration.
//
// A plain web component (no build step, no dependencies). Home Assistant
// passes `hass`, `narrow`, `route` and `panel`; everything else goes through
// the integration's WebSocket commands (lovense_wevibe/patterns/*, /toys,
// /toy) and the toy's own entities.
// Four modes: Remote (each channel by hand), Patterns (a player with the
// library), Together (every toy at once, each with its own feel) and Create
// (the editor, drawing and live recording).
// Modules: studio-model (pattern math), studio-strings (RU/EN),
// studio-control (Simple and Patterns), studio-select (dropdowns),
// studio-dialogs (in-panel dialogs), studio-recorder (live recording),
// studio-audio (audio -> pattern, loaded on demand), studio-focus (the
// editor's focus mode: styles and icons).

import {
  CATEGORY_COLORS,
  DOMAIN,
  INTERPOLATIONS,
  MAX_DURATION_MS,
  TRACK_TYPES,
  applyStroke,
  clamp,
  duration,
  escapeHtml,
  fromDict,
  isSigned,
  kindOf,
  round,
  sample,
  sampler,
  setLength,
  toDict,
  trackColor,
} from "./studio-model.js";
import { translator } from "./studio-strings.js";
import { DIALOG_STYLE, confirmDialog, openDialog, toast } from "./studio-dialogs.js";
import { RECORDER_STYLE, Recorder } from "./studio-recorder.js";
import { SELECT_STYLE, createSelect } from "./studio-select.js";
import { CONTROL_STYLE, ToyControl } from "./studio-control.js";
import { LOCK_STYLE, StudioLock, lockIcon } from "./studio-lock.js";
import { PICKER_STYLE, Picker } from "./studio-picker.js";
import { THEME_STYLE, applyTheme, haptic, themeForm } from "./studio-theme.js";
import { FOCUS_STYLE, focusIcon } from "./studio-focus.js";
import { TOGETHER_MODE_ICON, TOGETHER_STYLE, Together } from "./studio-together.js";

const GRID_MS = 50;
const CHART_PAD = 12;
const PREVIEW_LIMIT_MS = 30000;
const PREVIEW_DEBOUNCE_MS = 400;
const IMPORT_ACCEPT = ".funscript,.json,.csv,.txt";
const MODES = ["simple", "patterns", "together", "create"];
const MODE_KEY = "lovense_wevibe.studio.mode";
const NARROW = "(max-width: 640px)";
const LANDSCAPE_PHONE = "(max-height: 500px) and (orientation: landscape)";

const MODE_ICONS = {
  simple: "M3,17V19H9V17H3M3,5V7H13V5H3M13,21V19H21V17H13V15H11V21H13M7,9V11H3V13H7V15H9V9H7M21,13V11H11V13H21M15,9H17V7H21V5H17V3H15V9Z",
  patterns: "M21,3V15.5A3.5,3.5 0 0,1 17.5,19A3.5,3.5 0 0,1 14,15.5A3.5,3.5 0 0,1 17.5,12C18.04,12 18.55,12.12 19,12.34V6.47L9,8.6V17.5A3.5,3.5 0 0,1 5.5,21A3.5,3.5 0 0,1 2,17.5A3.5,3.5 0 0,1 5.5,14C6.04,14 6.55,14.12 7,14.34V6L21,3Z",
  create: "M9.75 20.85C11.53 20.15 11.14 18.22 10.24 17C9.35 15.75 8.12 14.89 6.88 14.06C6 13.5 5.19 12.8 4.54 12C4.26 11.67 3.69 11.06 4.27 10.94C4.86 10.82 5.88 11.4 6.4 11.62C7.31 12 8.21 12.44 9.05 12.96L10.06 11.26C8.5 10.23 6.5 9.32 4.64 9.05C3.58 8.89 2.46 9.11 2.1 10.26C1.78 11.25 2.29 12.25 2.87 13.03C4.24 14.86 6.37 15.74 7.96 17.32C8.3 17.65 8.71 18.04 8.91 18.5C9.12 18.94 9.07 18.97 8.6 18.97C7.36 18.97 5.81 18 4.8 17.36L3.79 19.06C5.32 20 7.88 21.47 9.75 20.85M20.84 5.25C21.06 5.03 21.06 4.67 20.84 4.46L19.54 3.16C19.33 2.95 18.97 2.95 18.76 3.16L17.74 4.18L19.82 6.26M11 10.92V13H13.08L19.23 6.85L17.15 4.77L11 10.92Z",
  together: TOGETHER_MODE_ICON,
};

const svgIcon = (path, size = 22) =>
  `<svg width="${size}" height="${size}" viewBox="0 0 24 24" aria-hidden="true"><path d="${path}" fill="currentColor"/></svg>`;

// the sidebar's mdi:sine-wave
const LOGO_ICON =
  "M16.5,21C13.5,21 12.31,16.76 11.05,12.28C10.14,9.04 9,5 7.5,5C4.11,5 4,11.93 4,12H2C2,11.63 2.06,3 7.5,3C10.5,3 11.71,7.25 12.97,11.74C13.83,14.8 15,19 16.5,19C19.94,19 20.03,12.07 20.03,12H22.03C22.03,12.37 21.97,21 16.5,21Z";
const PALETTE_ICON =
  "M17.5,12A1.5,1.5 0 0,1 16,10.5A1.5,1.5 0 0,1 17.5,9A1.5,1.5 0 0,1 19,10.5A1.5,1.5 0 0,1 17.5,12M14.5,8A1.5,1.5 0 0,1 13,6.5A1.5,1.5 0 0,1 14.5,5A1.5,1.5 0 0,1 16,6.5A1.5,1.5 0 0,1 14.5,8M9.5,8A1.5,1.5 0 0,1 8,6.5A1.5,1.5 0 0,1 9.5,5A1.5,1.5 0 0,1 11,6.5A1.5,1.5 0 0,1 9.5,8M6.5,12A1.5,1.5 0 0,1 5,10.5A1.5,1.5 0 0,1 6.5,9A1.5,1.5 0 0,1 8,10.5A1.5,1.5 0 0,1 6.5,12M12,3A9,9 0 0,0 3,12A9,9 0 0,0 12,21A1.5,1.5 0 0,0 13.5,19.5C13.5,19.11 13.35,18.76 13.11,18.5C12.88,18.23 12.73,17.88 12.73,17.5A1.5,1.5 0 0,1 14.23,16H16A5,5 0 0,0 21,11C21,6.58 16.97,3 12,3Z";
const FULLSCREEN_ICON = "M5,5H10V7H7V10H5V5M14,5H19V10H17V7H14V5M17,14H19V19H14V17H17V14M10,17V19H5V14H7V17H10Z";
const EXIT_FULLSCREEN_ICON = "M14,14H19V16H16V19H14V14M5,14H10V19H8V16H5V14M8,5H10V10H5V8H8V5M19,8V10H14V5H16V8H19Z";

const STYLE = `
:host { display: block; height: 100%; background: var(--primary-background-color); color: var(--primary-text-color); font-family: var(--paper-font-body1_-_font-family, inherit); font-size: 14px; position: relative; --radius: 16px; --radius-small: 12px; --soft-shadow: 0 1px 2px rgba(0, 0, 0, .05), 0 6px 20px rgba(0, 0, 0, .06); --ease: cubic-bezier(.2, .8, .2, 1); --spring: cubic-bezier(.34, 1.56, .64, 1); --accent-a: ${CATEGORY_COLORS.user}; --accent-b: #D4537E; --primary-color: var(--accent-a); }
* { box-sizing: border-box; }
[hidden] { display: none !important; }
/* one surface: the header is the page's own colour */
.toolbar { position: relative; display: flex; align-items: center; gap: 8px; height: var(--header-height, 56px); padding: 0 12px; color: var(--primary-text-color); background: var(--primary-background-color); --app-header-text-color: var(--primary-text-color); }
.toolbar .logo { display: inline-flex; color: var(--accent-a); }
.toolbar .title { font-size: 20px; font-weight: 700; letter-spacing: -.02em; flex: 1; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.toolbar .title .accent { background: linear-gradient(100deg, var(--accent-a), var(--accent-b)); -webkit-background-clip: text; background-clip: text; color: transparent; }
.credits { margin: 28px 0 4px; text-align: center; font-size: 12px; color: var(--secondary-text-color); }
.credits a { color: inherit; text-decoration: none; border-bottom: 1px dotted currentColor; }
.credits a:hover { color: var(--accent-a); }
:host(.focus) .credits { display: none; }
.toolbar button, .toolbar .sel-button { color: inherit; background: transparent; border-color: var(--divider-color); }
.toolbar .toy-select { max-width: 40vw; }
.toolbar .toy-select .sel-button { border-radius: 999px; }
.toolbar button:hover:not(:disabled), .toolbar .sel-button:hover:not(:disabled) { background: var(--secondary-background-color); border-color: var(--divider-color); }
.toolbar button.icon-button { width: 36px; padding: 0; display: inline-flex; align-items: center; justify-content: center; border: none; border-radius: 50%; }
.toolbar button.panic { background: #E24B4A; border-color: #E24B4A; color: white; font-weight: 500; border-radius: 999px; box-shadow: 0 2px 10px rgba(226, 75, 74, .35); }
.toolbar button.panic:hover:not(:disabled) { background: #c93b3a; border-color: #c93b3a; }
.status { display: inline-flex; align-items: center; gap: 8px; height: 32px; padding: 0 12px; border-radius: 999px; background: var(--secondary-background-color); color: var(--secondary-text-color); font-size: 13px; white-space: nowrap; }
.status .led { width: 8px; height: 8px; border-radius: 50%; background: #9e9e9e; }
.status.on .led { background: #5BD08A; box-shadow: 0 0 0 0 rgba(91, 208, 138, .7); animation: led 2.4s ease-out infinite; }
.status .battery { display: inline-flex; align-items: center; gap: 3px; }
.status .battery-icon { position: relative; width: 18px; height: 10px; border: 1.5px solid currentColor; border-radius: 3px; }
.status .battery-icon::after { content: ""; position: absolute; right: -4px; top: 2px; width: 2px; height: 3px; background: currentColor; border-radius: 0 1px 1px 0; }
.status .battery-icon i { position: absolute; left: 1px; top: 1px; bottom: 1px; border-radius: 1px; background: currentColor; }
.status.low .battery-icon i { background: var(--error-color, #db4437); }
.status:empty { display: none; }
@keyframes led { 70% { box-shadow: 0 0 0 7px rgba(91, 208, 138, 0); } 100% { box-shadow: 0 0 0 0 rgba(91, 208, 138, 0); } }
.body { position: relative; height: calc(100% - var(--header-height, 56px)); overflow: hidden; display: flex; flex-direction: column; }
.modes { flex: none; display: flex; justify-content: center; padding: 14px 16px 0; }
.modes .tabs { display: inline-flex; gap: 4px; padding: 4px; border-radius: 999px; background: var(--card-background-color); border: 1px solid var(--divider-color); box-shadow: var(--soft-shadow); }
.modes button { display: inline-flex; align-items: center; gap: 8px; height: 40px; padding: 0 18px; border: none; border-radius: 999px; background: transparent; color: var(--secondary-text-color); font-weight: 500; transition: background-color .25s var(--ease), color .25s, box-shadow .25s; }
.modes button.on { color: white; background: linear-gradient(135deg, var(--accent-a), var(--accent-b)); box-shadow: 0 4px 14px color-mix(in srgb, var(--accent-b) 35%, transparent); }
.modes button:hover:not(.on) { background: var(--secondary-background-color); color: var(--primary-text-color); }
main { flex: 1; min-height: 0; overflow: auto; padding: 18px 16px 28px; scroll-behavior: smooth; }
.content { max-width: 1180px; margin: 0 auto; }
.view[hidden] { display: none; }
.empty-actions { display: flex; gap: 8px; justify-content: center; flex-wrap: wrap; margin-top: 20px; }
.empty-actions button { border-radius: 999px; }
.plan { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin: 10px 0 2px; font-size: 12px; color: var(--secondary-text-color); }
.plan:empty { display: none; }
.chip { display: inline-flex; align-items: center; gap: 6px; padding: 4px 12px; border-radius: 999px; background: var(--secondary-background-color); color: var(--primary-text-color); animation: pop .25s var(--ease); }
.chip.unused { color: var(--secondary-text-color); text-decoration: line-through; }
input, button, .sel-button { font: inherit; color: var(--primary-text-color); background: var(--card-background-color); border: 1px solid var(--divider-color); border-radius: var(--radius-small); height: 36px; padding: 0 12px; transition: border-color .15s, background-color .15s, box-shadow .15s, transform .1s; }
input:focus, textarea:focus, .sel-button:focus-visible { outline: none; border-color: var(--primary-color); box-shadow: 0 0 0 3px color-mix(in srgb, var(--primary-color) 22%, transparent); }
input[type=range] { padding: 0; border: none; background: transparent; box-shadow: none; }
input[type=range], input[type=checkbox] { accent-color: var(--primary-color); }
button { cursor: pointer; white-space: nowrap; }
button:hover:not(:disabled), .sel-button:hover:not(:disabled) { border-color: var(--primary-color); background: color-mix(in srgb, var(--primary-color) 8%, var(--card-background-color)); }
button:active:not(:disabled) { transform: scale(.96); }
button.primary { background: var(--primary-color); color: var(--text-primary-color, white); border-color: var(--primary-color); box-shadow: 0 2px 8px color-mix(in srgb, var(--primary-color) 35%, transparent); }
button.primary:hover:not(:disabled) { background: color-mix(in srgb, var(--primary-color) 85%, black); }
button:disabled { opacity: .45; cursor: default; box-shadow: none; }
.segmented { display: inline-flex; padding: 3px; gap: 2px; border-radius: 999px; background: var(--secondary-background-color); }
.segmented button { border: none; border-radius: 999px; height: 30px; background: transparent; }
.segmented button.on { background: var(--card-background-color); color: var(--primary-color); box-shadow: 0 1px 4px rgba(0, 0, 0, .15); font-weight: 500; }
.search { width: 100%; margin-bottom: 10px; border-radius: 999px; padding: 0 16px; }
.group { display: flex; align-items: center; gap: 6px; margin: 16px 0 4px; font-size: 12px; letter-spacing: .02em; color: var(--secondary-text-color); }
.dot { width: 8px; height: 8px; border-radius: 50%; flex: none; }
.item { display: flex; align-items: center; gap: 8px; padding: 8px 12px; border-radius: var(--radius-small); cursor: pointer; transition: background-color .15s, padding-left .2s var(--ease); }
.item span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.item:hover { background: var(--secondary-background-color); padding-left: 16px; }
.item.selected { background: color-mix(in srgb, var(--item-color, var(--primary-color)) 16%, transparent); font-weight: 500; }
.item.selected::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: var(--item-color, var(--primary-color)); flex: none; }
.row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-bottom: 14px; }
.grow { flex: 1; min-width: 120px; }
.card { background: var(--card-background-color); border-radius: var(--ha-card-border-radius, var(--radius)); border: 1px solid var(--divider-color); box-shadow: var(--soft-shadow); padding: 16px; margin-bottom: 14px; animation: rise .35s var(--ease) both; }
.editor > * { animation: rise .35s var(--ease) both; }
.editor > *:nth-child(2) { animation-delay: .04s; }
.editor > *:nth-child(3) { animation-delay: .08s; }
.legend { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin: 12px 0 10px; }
.legend-chip { --c: var(--primary-color); display: inline-flex; align-items: center; gap: 8px; height: 34px; padding: 0 12px; border-radius: 999px; background: var(--secondary-background-color); border: 1px solid transparent; transition: background-color .2s, border-color .2s, box-shadow .2s; }
.legend-chip .dot { width: 10px; height: 10px; background: var(--c); }
.legend-chip .count { color: var(--secondary-text-color); font-size: 12px; }
.legend-chip.active { background: color-mix(in srgb, var(--c) 16%, var(--card-background-color)); border-color: var(--c); box-shadow: 0 2px 10px color-mix(in srgb, var(--c) 25%, transparent); font-weight: 500; }
.legend-chip .remove { display: inline-flex; width: 20px; height: 20px; margin-right: -6px; align-items: center; justify-content: center; border-radius: 50%; color: var(--secondary-text-color); }
.legend-chip .remove:hover { background: color-mix(in srgb, var(--c) 25%, transparent); color: var(--primary-text-color); }
.legend .add-track .sel-button { border-radius: 999px; height: 34px; border-style: dashed; }
.steps-note { color: var(--secondary-text-color); font-size: 12px; }
.lanes { overflow-x: auto; scrollbar-width: thin; border-radius: var(--radius-small); }
svg.chart { display: block; touch-action: none; user-select: none; background: var(--secondary-background-color); border-radius: var(--radius-small); cursor: crosshair; }
svg.chart.draw { cursor: cell; }
svg.chart.readonly { cursor: default; }
.curve { fill: none; stroke-width: 3; stroke-linecap: round; stroke-linejoin: round; }
.curve.ghost { stroke-width: 2; opacity: .55; transition: opacity .2s; }
.hit { fill: none; stroke: transparent; stroke-width: 16; cursor: pointer; pointer-events: stroke; }
.hit:hover + .curve.ghost, .curve.ghost:hover { opacity: .9; }
.stroke { fill: none; stroke-width: 3; stroke-dasharray: 6 4; stroke-linecap: round; }
.point { stroke: var(--card-background-color); stroke-width: 2.5; cursor: grab; transition: r .15s var(--ease); }
.point:hover { r: 8; }
.point.selected { r: 9; stroke: var(--primary-text-color); }
.midline { stroke: var(--divider-color); stroke-dasharray: 4 4; }
.grid { stroke: var(--divider-color); stroke-width: 1; opacity: .7; }
.grid.level { opacity: .35; }
svg.chart .label { fill: var(--secondary-text-color); font-size: 11px; }
.staircase { fill: none; stroke-width: 2; stroke-dasharray: 5 4; opacity: .8; }
.step-guide { stroke: var(--divider-color); stroke-width: 1; stroke-dasharray: 2 6; }
.cursor { stroke: #E24B4A; stroke-width: 2; filter: drop-shadow(0 0 4px rgba(226, 75, 74, .8)); }
.cursor-dot { fill: #fff; stroke-width: 3; }
.notice { padding: 12px 14px; border-radius: var(--radius-small); background: color-mix(in srgb, ${CATEGORY_COLORS.pack} 12%, var(--card-background-color)); color: var(--primary-text-color); margin-bottom: 14px; }
.hint { font-size: 12px; color: var(--secondary-text-color); margin-top: 4px; }
.empty { padding: 48px 16px; text-align: center; color: var(--secondary-text-color); line-height: 1.6; }
.empty svg { display: block; width: 180px; height: 90px; margin: 0 auto 18px; }
.empty .wave-bg { stroke: color-mix(in srgb, var(--accent-a) 25%, transparent); }
.empty .wave-flow { stroke: url(#empty-gradient); stroke-dasharray: 90 400; animation: flow 3.2s linear infinite; }
.small { height: 32px; padding: 0 10px; font-size: 13px; }
label.check { display: inline-flex; align-items: center; gap: 8px; cursor: pointer; }
/* every checkbox is a jelly switch */
input[type=checkbox] { -webkit-appearance: none; appearance: none; position: relative; flex: none; width: 40px; height: 24px; margin: 0; padding: 0; border: none; border-radius: 999px; background: var(--secondary-background-color); box-shadow: inset 0 0 0 1px var(--divider-color); cursor: pointer; transition: background-color .25s, box-shadow .25s; }
input[type=checkbox]::after { content: ""; position: absolute; top: 3px; left: 3px; width: 18px; height: 18px; border-radius: 999px; background: #fff; box-shadow: 0 1px 3px rgba(0, 0, 0, .3); transition: transform .4s var(--spring), width .2s var(--ease); }
input[type=checkbox]:checked { background: linear-gradient(135deg, var(--accent-a), var(--accent-b)); box-shadow: none; }
input[type=checkbox]:checked::after { transform: translateX(16px); }
input[type=checkbox]:active:not(:disabled)::after { width: 23px; }
input[type=checkbox]:checked:active:not(:disabled)::after { transform: translateX(11px); }
input[type=checkbox]:focus-visible { outline: none; box-shadow: 0 0 0 3px color-mix(in srgb, var(--accent-a) 30%, transparent); }
input[type=checkbox]:disabled { opacity: .45; cursor: default; }
.length input { width: 90px; }
.drop { position: absolute; inset: 12px; z-index: 8; display: none; align-items: center; justify-content: center; background: color-mix(in srgb, var(--accent-a) 14%, transparent); border: 3px dashed var(--accent-a); border-radius: var(--radius); font-size: 18px; pointer-events: none; backdrop-filter: blur(3px); }
:host(.dragging) .drop { display: flex; animation: pop .2s var(--ease); }
.dropzone { border: 2px dashed var(--divider-color); border-radius: var(--radius-small); padding: 22px; text-align: center; color: var(--secondary-text-color); cursor: pointer; transition: border-color .15s, background-color .15s; }
.dropzone:hover { border-color: var(--accent-a); background: color-mix(in srgb, var(--accent-a) 6%, transparent); }
.dropzone.has-file { border-color: var(--accent-a); border-style: solid; color: var(--primary-text-color); }
.slider-row { display: grid; grid-template-columns: 150px minmax(0, 1fr) 48px; align-items: center; gap: 8px; margin: 6px 0; font-size: 13px; }
.mini { width: 100%; height: 70px; background: var(--secondary-background-color); border-radius: var(--radius-small); display: block; }
.dialog .sel { display: flex; }
@keyframes rise { from { opacity: 0; transform: translateY(6px); } }
@keyframes pop { from { opacity: 0; transform: scale(.94); } }
@keyframes flow { to { stroke-dashoffset: -490; } }
:host(.fullscreen) .toolbar { padding-top: env(safe-area-inset-top); height: calc(var(--header-height, 56px) + env(safe-area-inset-top)); }
@media (max-width: 640px) {
  .toolbar .title, .toolbar .panic .label, .status .status-text { display: none; }
  .toolbar { gap: 6px; padding: 0 6px; }
  .toolbar .toy-select { max-width: 34vw; }
  .toolbar button.icon-button { width: 32px; }
  main { padding: 12px 10px 20px; }
  /* a floating glass bar, always in reach of the thumb */
  .modes { position: fixed; left: 12px; right: 12px; bottom: calc(12px + env(safe-area-inset-bottom)); z-index: 7; padding: 0; pointer-events: none; }
  .modes .tabs { pointer-events: auto; display: grid; grid-template-columns: repeat(4, 52px); padding: 6px 10px; gap: 8px; border-radius: 999px; background: color-mix(in srgb, var(--card-background-color) 70%, transparent); -webkit-backdrop-filter: blur(20px) saturate(1.6); backdrop-filter: blur(20px) saturate(1.6); border: 1px solid color-mix(in srgb, var(--primary-text-color) 10%, transparent); box-shadow: 0 12px 32px rgba(0, 0, 0, .22), inset 0 1px 0 rgba(255, 255, 255, .25); }
  .modes button { justify-content: center; width: 52px; height: 48px; padding: 0; border-radius: 999px; }
  .modes button span { display: none; }
  main { padding-bottom: calc(88px + env(safe-area-inset-bottom)); }
}
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { animation: none !important; transition: none !important; } }
${DIALOG_STYLE}
${RECORDER_STYLE}
${SELECT_STYLE}
${CONTROL_STYLE}
${LOCK_STYLE}
${PICKER_STYLE}
${THEME_STYLE}
${FOCUS_STYLE}
${TOGETHER_STYLE}
.content.swipe-next { animation: swipe-next .32s var(--ease); }
.content.swipe-prev { animation: swipe-prev .32s var(--ease); }
@keyframes swipe-next { from { opacity: .3; transform: translateX(48px); } }
@keyframes swipe-prev { from { opacity: .3; transform: translateX(-48px); } }
.modes button { transition: background-color .25s var(--ease), color .25s, box-shadow .25s, transform .35s var(--spring); }
.modes button:active { transform: scale(.93); }
/* the chosen mode keeps its colour on hover and glows; pressed again, it boings */
.modes button.on, .modes button.on:hover:not(:disabled) { color: white; border-color: transparent; background: linear-gradient(135deg, var(--accent-a), var(--accent-b)); }
.modes button.on:hover:not(:disabled) { box-shadow: 0 6px 22px color-mix(in srgb, var(--accent-b) 50%, transparent), 0 0 0 4px color-mix(in srgb, var(--accent-a) 16%, transparent); transform: scale(1.04); }
.modes button.boing { animation: boing .55s var(--spring); }
@keyframes boing { 20% { transform: scale(1.12, .84); } 45% { transform: scale(.93, 1.08); } 70% { transform: scale(1.04, .97); } }
.modes button svg { pointer-events: none; }
@media (max-width: 640px) {
  /* the dock: icons only, the chosen one in colour */
  .modes button.on, .modes button.on:hover:not(:disabled) { background: transparent; box-shadow: none; color: var(--accent-a); transform: none; }
  .modes button svg { transition: transform .3s var(--spring); }
  .modes button.on svg { transform: scale(1.18); }
  .modes button:hover:not(.on) { background: transparent; }
}
@media (max-width: 420px) { .toolbar .logo { display: none; } }
:host(.calm) *, :host(.calm) *::before, :host(.calm) *::after { animation: none !important; transition: none !important; }
`;

const REPO_URL = "https://github.com/FLab-Projects/Lovense-WeVibe-Home-Assistant-integration";

function creditsHtml(version) {
  return `With ❤️ for ❤️ by f1x6r · <a href="${REPO_URL}" target="_blank" rel="noopener">GitHub</a>${version ? ` · v${escapeHtml(version)}` : ""}`;
}

function readMode() {
  try {
    const mode = localStorage.getItem(MODE_KEY);
    return MODES.includes(mode) ? mode : "simple";
  } catch {
    return "simple";
  }
}

class LovensePatternStudio extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._t = translator(() => this._hass);
    this._library = [];
    this._toys = [];
    this._toyId = null;
    this._view = readMode();
    this._selectedId = null;
    this._item = null; // library summary of the selected pattern
    this._draft = null;
    this._dirty = false;
    this._selected = null; // {track, frame}
    this._activeTrack = null;
    this._zoom = 1;
    this._mode = "points";
    this._stretch = false;
    this._preview = null;
    this._previewTimer = null;
    this._previewSync = null;
    this._raf = null;
    this._drag = null;
    this._recorder = null;
    this._control = new ToyControl({
      t: this._t,
      ws: (type, data) => this._ws(type, data),
      hass: () => this._hass,
      toast: (message) => this._toast(message),
      fail: (err) => this._fail(err),
      library: () => this._library,
      onEdit: (id) => this._editFromPlayer(id),
      dialogRoot: () => this.shadowRoot,
      onLibraryChanged: () => this._afterLibraryChange(),
      onCreate: () => this._setView("create"),
    });
    this._together = new Together({
      t: this._t,
      ws: (type, data) => this._ws(type, data),
      hass: () => this._hass,
      toys: () => this._toys,
      library: () => this._library,
      favorites: () => this._control.user.favorites,
      fail: (err) => this._fail(err),
      toast: (message) => this._toast(message),
      dialogRoot: () => this.shadowRoot,
    });
    this._picking = false;
    this._picker = new Picker({
      t: this._t,
      library: () => this._library,
      favorites: () => this._control.user.favorites,
      selectedId: () => this._selectedId,
      onOpen: (id) => (id === this._selectedId && this._draft ? this._showPicker(false) : this._select(id)),
      onAction: (action) =>
        ({
          new: () => this._newPattern(),
          record: () => this._openRecorder(),
          import: () => this._importDialog(),
          audio: () => this._audioDialog(),
        })[action](),
      onFavorite: (id, favorite) => this._control.setFavorite(id, favorite),
      onMore: (id) => this._control.moreMenu(id),
      onBack: () => this._showPicker(false),
    });
    this._onKey = (event) => this._handleKey(event);
    this._onResize = () => {
      this._renderChart();
      if (this._focus === "edit") this._fitLandscape();
    };
    this._onFullscreen = () => this._renderFullscreen();
    this._onPaste = (event) => this._handlePaste(event);
    this._lock = new StudioLock({
      host: this,
      t: this._t,
      ws: (type, data) => this._ws(type, data),
      onStop: () => this._stopAll(),
      onLocked: (locked) => {
        if (!locked) return;
        // nothing keeps running behind the curtain
        this._recorder?.close();
        if (this._preview) this._stopPreview();
        this.shadowRoot.querySelectorAll(".dialog-backdrop, .sel-pop").forEach((node) => node.remove());
      },
    });
  }

  // -- Home Assistant panel API ---------------------------------------------------

  set hass(hass) {
    const previous = this._hass;
    this._hass = hass;
    if (this._menuButton) this._menuButton.hass = hass;
    if (!previous) {
      this._start();
      return;
    }
    // Home Assistant may send several states in a burst (a slider move writes
    // every entity of the toy): draw once per frame, not once per state
    if (this._view === "together" && this._together.touched(previous, hass)) this._schedule("together");
    if (this._control.touched(previous, hass)) this._schedule("control");
  }

  _schedule(what) {
    this._dirtyParts = this._dirtyParts || new Set();
    this._dirtyParts.add(what);
    if (this._frame) return;
    this._frame = requestAnimationFrame(() => {
      this._frame = null;
      const parts = this._dirtyParts;
      this._dirtyParts = new Set();
      if (parts.has("together") && this._view === "together") this._together.update();
      if (parts.has("control")) {
        this._renderStatus();
        if (this._view !== "create" && this._view !== "together") this._control.update();
      }
    });
  }

  get hass() {
    return this._hass;
  }

  set narrow(narrow) {
    this._narrow = narrow;
    if (this._menuButton) this._menuButton.narrow = narrow;
  }

  set panel(panel) {
    this._panel = panel;
    const credits = this.shadowRoot.querySelector(".credits");
    if (credits) credits.innerHTML = creditsHtml(panel?.config?.version);
  }

  set route(route) {
    this._route = route;
  }

  connectedCallback() {
    window.addEventListener("keydown", this._onKey);
    window.addEventListener("resize", this._onResize);
    document.addEventListener("fullscreenchange", this._onFullscreen);
    window.addEventListener("paste", this._onPaste);
    applyTheme(this); // not in the constructor: a new element may not have attributes yet
    this._lock.check();
  }

  disconnectedCallback() {
    window.removeEventListener("keydown", this._onKey);
    window.removeEventListener("resize", this._onResize);
    document.removeEventListener("fullscreenchange", this._onFullscreen);
    window.removeEventListener("paste", this._onPaste);
    if (this._preview) this._stopPreview();
    this._recorder?.close();
    this._control.destroy();
  }

  // -- helpers -------------------------------------------------------------------

  _ws(type, data = {}) {
    return this._hass.callWS({ type: `${DOMAIN}/${type}`, ...data });
  }

  _toast(message) {
    toast(this, message);
  }

  _fail(err) {
    console.error("Pattern Studio:", err);
    this._toast(err?.message || this._t("error"));
  }

  get _editable() {
    return !this._item || this._item.editable;
  }

  get _isAdmin() {
    return !!this._hass?.user?.is_admin;
  }

  _toy() {
    return this._toys.find((toy) => toy.device_id === this._toyId) || null;
  }

  _trackLabel(track) {
    const [kind, index] = track.split(":");
    // number the motors once there is more than one: Vibration 1, 2, 3
    const several =
      Object.keys(this._draft?.tracks || {}).some((name) => name.startsWith(`${kind}:`)) ||
      (this._control.map?.outputs || []).filter((output) => output.kind === kind).length > 1;
    const number = index ? ` ${Number(index) + 1}` : several ? " 1" : "";
    return `${this._t(`track_${kind}`)}${number}`;
  }

  // -- startup ---------------------------------------------------------------------

  async _start() {
    this.classList.add("locked"); // nothing shows until the PIN question is answered
    this._renderShell();
    await this._lock.load();
    if (!this._lock.locked) this.classList.remove("locked");
    this._renderLockButton();
    this._control.userLoaded = true;
    await Promise.all([this._loadLibrary(), this._loadToys(), this._control.loadUser()]);
    this._renderLibrary();
    // the dashboard card's pencil: /pattern-studio?edit=<pattern id>
    const edit = new URLSearchParams(location.search).get("edit");
    if (edit) {
      history.replaceState(history.state, "", location.pathname);
      this._editFromPlayer(edit);
    }
  }

  async _loadLibrary() {
    try {
      this._library = (await this._ws("patterns/list")).patterns;
    } catch (err) {
      this._fail(err);
    }
    this._renderLibrary();
    if (this._view === "patterns") this._control.renderLibrary();
  }

  /** A pattern was renamed or deleted from a list: refresh, keep the editor honest. */
  async _afterLibraryChange() {
    await this._loadLibrary();
    const item = this._library.find((entry) => entry.id === this._selectedId);
    if (this._selectedId && !item) {
      // deleted while open: what is on screen becomes an unsaved copy
      this._selectedId = null;
      this._item = null;
      if (this._draft) this._dirty = true;
      this._renderEditor();
    } else if (item && this._draft && item.name !== this._draft.name && !this._dirty) {
      this._draft.name = item.name;
      this._item = item;
      const input = this.shadowRoot.querySelector(".editor .name");
      if (input) input.value = item.name;
    }
  }

  async _loadToys() {
    const before = JSON.stringify(this._toys);
    try {
      this._toys = (await this._ws("toys")).toys;
    } catch (err) {
      this._fail(err);
      this._toys = [];
    }
    // the list reloads when the picker opens: nothing new, nothing redrawn
    if (before === JSON.stringify(this._toys) && this._control.map) return;
    let changed = false;
    if (!this._toys.some((toy) => toy.device_id === this._toyId)) {
      const connected = this._toys.find((toy) => toy.connected) || this._toys[0];
      this._toyId = connected ? connected.device_id : null;
      changed = true;
    }
    this._renderToySelect();
    if (changed || !this._control.map) await this._control.setToy(this._toy());
    this._renderStatus();
    this._renderView();
    this._renderChart(); // the toy's steps, volume or start level may have changed
  }

  async _setToy(id) {
    if (id === this._toyId) return;
    if (this._preview) this._stopPreview();
    this._recorder?.close();
    this._toyId = id;
    await this._control.setToy(this._toy());
    this._renderStatus();
    this._renderView();
    this._updatePlan();
    this._renderChart();
  }

  // -- shell -----------------------------------------------------------------------

  _renderShell() {
    const t = this._t;
    this.shadowRoot.innerHTML = `
      <style>${STYLE}</style>
      <div class="toolbar">
        <button class="icon-button back-button" hidden title="${escapeHtml(t("back"))}" aria-label="${escapeHtml(t("back"))}">${focusIcon("back", 24)}</button>
        <span class="menu"></span>
        <span class="logo" aria-hidden="true">${svgIcon(LOGO_ICON, 26)}</span>
        <span class="title">Pattern <span class="accent">Studio</span></span>
        <span class="toy-slot"></span>
        <span class="status"></span>
        <button class="icon-button palette" title="${escapeHtml(t("theme_title"))}" aria-label="${escapeHtml(t("theme_title"))}">${svgIcon(PALETTE_ICON, 20)}</button>
        <button class="icon-button lock-button" hidden></button>
        <button class="icon-button fullscreen" title="${escapeHtml(t("fullscreen"))}" aria-label="${escapeHtml(t("fullscreen"))}"></button>
        <button class="panic small" title="${escapeHtml(t("stop_all_hint"))}">■<span class="label"> ${escapeHtml(t("stop_all"))}</span></button>
      </div>
      <div class="body">
        <nav class="modes"><div class="tabs" role="tablist">
          ${MODES.map(
            (mode) =>
              `<button role="tab" data-view="${mode}" aria-selected="${mode === this._view}" class="${mode === this._view ? "on" : ""}">${svgIcon(MODE_ICONS[mode])}<span>${escapeHtml(t(`mode_${mode}`))}</span></button>`
          ).join("")}
        </div></nav>
        <main><div class="content">
          <div class="view view-control"></div>
          <div class="view view-together" hidden></div>
          <div class="view view-create">
            <div class="recorder-slot"></div>
            <div class="picker-slot"></div>
            <div class="editor"></div>
          </div>
          <footer class="credits">${creditsHtml(this._panel?.config?.version)}</footer>
        </div></main>
      </div>
      <div class="drop">${escapeHtml(t("import_drop"))}</div>`;
    const menu = document.createElement("ha-menu-button");
    menu.hass = this._hass;
    menu.narrow = this._narrow;
    this._menuButton = menu;
    const root = this.shadowRoot;
    root.querySelector(".menu").append(menu);

    this._toySelect = createSelect({
      className: "toy-select small",
      ariaLabel: "toy",
      placeholder: t("no_toys"),
      onChange: (id) => this._setToy(id),
    });
    this._toySelect.querySelector(".sel-button").addEventListener("pointerdown", () => this._loadToys());
    root.querySelector(".toy-slot").append(this._toySelect);

    root.querySelector(".panic").addEventListener("click", () => this._stopAll());
    root.querySelector(".fullscreen").addEventListener("click", () => this._toggleFullscreen());
    root.querySelector(".lock-button").addEventListener("click", () => (this._isAdmin ? this._pinDialog() : this._lock.lock()));
    root.querySelector(".modes").addEventListener("click", (event) => {
      const button = event.target.closest("[data-view]");
      if (!button) return;
      if (button.dataset.view === this._view) {
        // already here: a jelly boing, like the orb
        haptic([4, 30, 4]);
        button.classList.remove("boing");
        void button.offsetWidth;
        button.classList.add("boing");
        return;
      }
      this._setView(button.dataset.view);
    });
    root.querySelector(".back-button").addEventListener("click", () => this._goBack());
    root.querySelector(".palette").addEventListener("click", () => this._themeDialog());
    this._bindSwipe(root.querySelector("main"));

    // drop a pattern file anywhere on the panel
    this.addEventListener("dragover", (event) => {
      if (![...(event.dataTransfer?.types || [])].includes("Files")) return;
      event.preventDefault();
      this.classList.add("dragging");
    });
    this.addEventListener("dragleave", (event) => {
      if (event.target === this) this.classList.remove("dragging");
    });
    this.addEventListener("drop", (event) => {
      event.preventDefault();
      this.classList.remove("dragging");
      const file = event.dataTransfer?.files?.[0];
      if (file) {
        this._setView("create");
        this._importDialog(file);
      }
    });

    this._renderFullscreen();
    this._renderToySelect();
    this._renderLibrary();
    this._renderEditor();
    this._renderView();
  }

  _setView(view) {
    if (!MODES.includes(view)) return;
    if (view !== "create") this._recorder?.close();
    const from = MODES.indexOf(this._view);
    this._view = view;
    haptic(6);
    const content = this.shadowRoot.querySelector(".content");
    if (content && from !== MODES.indexOf(view)) {
      content.classList.remove("swipe-next", "swipe-prev");
      void content.offsetWidth;
      content.classList.add(MODES.indexOf(view) > from ? "swipe-next" : "swipe-prev");
    }
    try {
      localStorage.setItem(MODE_KEY, view);
    } catch {
      /* private mode: the choice lasts this visit */
    }
    this.shadowRoot.querySelectorAll(".modes [data-view]").forEach((button) => {
      button.classList.toggle("on", button.dataset.view === view);
      button.setAttribute("aria-selected", String(button.dataset.view === view));
    });
    this._renderView();
    if (view === "create") this._renderChart();
    this.shadowRoot.querySelector("main")?.scrollTo({ top: 0 });
  }

  _renderView() {
    const root = this.shadowRoot;
    const control = root.querySelector(".view-control");
    const create = root.querySelector(".view-create");
    if (!control || !create) return;
    const together = root.querySelector(".view-together");
    const editing = this._view === "create";
    const both = this._view === "together";
    control.hidden = editing || both;
    create.hidden = !editing;
    together.hidden = !both;
    if (!both) this._together.destroy();
    if (editing) {
      this._control.destroy();
      this._renderCreate();
    } else if (both) {
      this._control.destroy();
      this._together.render(together);
      this._renderFocus();
    } else {
      this._control.render(control, this._view);
      this._renderFocus();
    }
  }

  /** "edit" or "record" while a pattern is being made (focus mode), else null. */
  get _focus() {
    if (this._view !== "create") return null;
    if (this._recorder) return "record";
    return this._draft && !this._picking ? "edit" : null;
  }

  /** Focus mode: a back arrow instead of the menu, nothing but the work itself. */
  _renderFocus() {
    const focus = this._focus;
    this.classList.toggle("focus", !!focus);
    this.classList.toggle("focus-edit", focus === "edit");
    this.classList.toggle("focus-record", focus === "record");
    const root = this.shadowRoot;
    const back = root.querySelector(".back-button");
    if (back) back.hidden = !focus;
    const title = root.querySelector(".toolbar .title");
    if (title) {
      if (focus) title.textContent = this._t(focus === "record" ? "record_title" : "editor_title");
      else title.innerHTML = 'Pattern <span class="accent">Studio</span>';
    }
  }

  /**
   * The back arrow (and Escape): out of the recorder or the editor, to the
   * start page. Unsaved changes are asked about here, on the way out.
   */
  async _goBack() {
    if (this._recorder) {
      this._recorder.close(); // a running recording is kept and opens in the editor
      return;
    }
    if (this._leaving) return;
    this._leaving = true;
    try {
      if (this._dirty && this._editable) {
        const t = this._t;
        const { action } = await openDialog(this.shadowRoot, {
          title: t("leave_title"),
          text: t("discard_text", { name: this._draft?.name || t("new_name") }),
          actions: [
            { id: "discard", label: t("leave_discard"), kind: "danger" },
            { id: "cancel", label: t("cancel") },
            { id: "save", label: t("save"), kind: "primary" },
          ],
        });
        if (action === "cancel") return;
        if (action === "save" && !(await this._save())) return;
      }
      if (this._preview) this._stopPreview();
      haptic(6);
      this._selectedId = null;
      this._item = null;
      this._draft = null;
      this._dirty = false;
      this._selected = null;
      this._picking = true;
      this._renderEditor(); // no draft: the start page
    } finally {
      this._leaving = false;
    }
  }

  /** Create mode's start page (the library as cards) or the editor. */
  _showPicker(show) {
    this._picking = show;
    this._renderCreate();
  }

  _renderCreate() {
    const root = this.shadowRoot;
    const slot = root.querySelector(".picker-slot");
    if (!slot) return;
    // the recorder takes the page while it is open
    const picking = (this._picking || !this._draft) && !this._recorder;
    slot.hidden = !picking;
    root.querySelector(".editor").hidden = picking || !!this._recorder;
    if (picking) {
      this._picker.render(slot, { resume: this._draft ? { name: this._draft.name, dirty: this._dirty } : null });
    } else {
      slot.innerHTML = "";
      if (!this._recorder) this._renderChart();
    }
    this._renderFocus();
    if (this._focus === "edit") this._fitLandscape();
  }

  /** Swipe left or right on a phone to change modes (not on sliders, charts, pads). */
  _bindSwipe(main) {
    let start = null;
    const busy = "input, textarea, button, svg.chart, .cap-slider, .orb-wrap, .lib, .picker-grid, .sel-pop, .rng, .lanes";
    main.addEventListener("pointerdown", (event) => {
      if (event.pointerType !== "touch" || event.target.closest(busy) || this._focus) return;
      start = { x: event.clientX, y: event.clientY, at: performance.now() };
    });
    main.addEventListener("pointerup", (event) => {
      if (!start) return;
      const dx = event.clientX - start.x;
      const dy = event.clientY - start.y;
      const quick = performance.now() - start.at < 600;
      start = null;
      if (!quick || Math.abs(dx) < 70 || Math.abs(dy) > Math.abs(dx) * 0.6) return;
      const index = MODES.indexOf(this._view) + (dx < 0 ? 1 : -1);
      if (index >= 0 && index < MODES.length) this._setView(MODES[index]);
    });
    main.addEventListener("pointercancel", () => (start = null));
  }

  async _themeDialog() {
    const t = this._t;
    const form = themeForm(t, this, () => this._control.drawArt?.());
    await openDialog(this.shadowRoot, {
      title: t("theme_title"),
      content: `<p class="hint" style="margin-top:0">${escapeHtml(t("theme_hint"))}</p>${form.html}<p class="credits" style="margin:18px 0 0">${creditsHtml(this._panel?.config?.version)}</p>`,
      actions: [{ id: "done", label: t("close"), kind: "primary" }],
      onOpen: (dialog) => form.bind(dialog),
    });
  }

  _renderToySelect() {
    const select = this._toySelect;
    if (!select) return;
    select.setOptions(
      this._toys.map((toy) => ({
        value: toy.device_id,
        label: toy.name,
        color: toy.connected ? "#5BD08A" : "#9e9e9e",
        hint: toy.connected ? "" : this._t("offline"),
      })),
      this._toyId
    );
    select.disabled = !this._toys.length;
  }

  _renderStatus() {
    const box = this.shadowRoot.querySelector(".status");
    if (!box) return;
    const toy = this._toy();
    if (!toy) {
      box.innerHTML = "";
      return;
    }
    const states = this._hass?.states || {};
    const entities = this._control.map?.entities || {};
    const connectedState = states[entities.connected]?.state;
    const connected = connectedState ? connectedState === "on" : toy.connected;
    const battery = Number(states[entities.battery]?.state);
    const hasBattery = Number.isFinite(battery);
    box.classList.toggle("on", connected);
    box.classList.toggle("low", hasBattery && battery <= 20);
    box.title = this._t(connected ? "connected" : "disconnected");
    box.innerHTML = `<span class="led"></span><span class="status-text">${escapeHtml(this._t(connected ? "connected" : "disconnected"))}</span>${
      hasBattery ? `<span class="battery"><span class="battery-icon"><i style="width:${clamp(battery, 0, 100) * 0.13}px"></i></span>${Math.round(battery)}%</span>` : ""
    }`;
  }

  _renderLockButton() {
    const button = this.shadowRoot.querySelector(".lock-button");
    if (!button) return;
    const enabled = this._lock.status.enabled;
    const label = this._t(this._isAdmin ? "pin_settings" : "lock_now");
    button.hidden = !enabled && !this._isAdmin;
    button.innerHTML = lockIcon(20);
    button.title = label;
    button.setAttribute("aria-label", label);
    button.style.opacity = enabled ? "1" : ".6";
  }

  /** Admin: set, change or remove the PIN; lock right away. */
  async _pinDialog() {
    const t = this._t;
    const status = this._lock.status;
    const content = `
      <p class="hint" style="margin-top:0;line-height:1.5">${escapeHtml(t("pin_hint"))}</p>
      <label class="field">${escapeHtml(t("pin_new"))}</label>
      <input class="pin-1" type="password" inputmode="numeric" autocomplete="new-password" maxlength="8">
      <label class="field">${escapeHtml(t("pin_repeat"))}</label>
      <input class="pin-2" type="password" inputmode="numeric" autocomplete="new-password" maxlength="8">
      <label class="field">${escapeHtml(t("pin_auto"))}</label>
      <input class="pin-minutes" type="number" min="1" max="240" step="1" value="${status.lock_minutes || 5}">`;
    const actions = [];
    if (status.enabled) actions.push({ id: "remove", label: t("pin_remove") });
    actions.push({ id: "cancel", label: t("cancel") });
    if (status.enabled) actions.push({ id: "lock", label: t("lock_now") });
    actions.push({ id: "save", label: t("pin_save"), kind: "primary" });
    const { action } = await openDialog(this.shadowRoot, {
      title: t("pin_title"),
      content,
      actions,
      validate: async (dialog, chosen) => {
        if (chosen === "lock") return "";
        const minutes = clamp(Math.round(Number(dialog.querySelector(".pin-minutes").value) || 5), 1, 240);
        try {
          if (chosen === "remove") {
            await this._lock.setStatus(await this._ws("studio/set_pin", { pin: null, lock_minutes: minutes }));
            this._toast(t("pin_removed"));
            return "";
          }
          const pin = dialog.querySelector(".pin-1").value.trim();
          const again = dialog.querySelector(".pin-2").value.trim();
          if (!pin && !again && status.enabled) {
            // only the minutes changed: no "pin" keeps the PIN
            await this._lock.setStatus(await this._ws("studio/set_pin", { lock_minutes: minutes }));
            return "";
          }
          if (!/^\d{4,8}$/.test(pin)) return t("pin_bad");
          if (pin !== again) return t("pin_mismatch");
          await this._lock.setStatus(await this._ws("studio/set_pin", { pin, lock_minutes: minutes }));
          this._toast(t("pin_saved"));
        } catch (err) {
          return err?.message || t("error");
        }
        return "";
      },
    });
    this._renderLockButton();
    if (action === "lock") this._lock.lock();
  }

  _toggleFullscreen() {
    if (document.fullscreenElement) document.exitFullscreen?.();
    else this.requestFullscreen?.({ navigationUI: "hide" })?.catch?.((err) => this._fail(err));
  }

  _renderFullscreen() {
    const button = this.shadowRoot.querySelector(".fullscreen");
    if (!button) return;
    const supported = !!(this.requestFullscreen && document.fullscreenEnabled !== false);
    const active = document.fullscreenElement === this;
    button.hidden = !supported;
    button.innerHTML = svgIcon(active ? EXIT_FULLSCREEN_ICON : FULLSCREEN_ICON);
    this.classList.toggle("fullscreen", active);
  }

  _renderPreviewButton() {
    const button = this.shadowRoot.querySelector(".preview");
    if (!button) return;
    button.innerHTML = this._preview
      ? `${focusIcon("stop", 18)}<span class="btn-text">${escapeHtml(this._t("stop"))}</span>`
      : `${focusIcon("play", 18)}<span class="btn-text">${escapeHtml(this._t("preview"))}</span>`;
    button.title = this._t(this._preview ? "stop" : "preview_hint");
    button.classList.toggle("active", !!this._preview);
    button.disabled = !this._draft || !this._toyId;
  }

  _renderLibrary() {
    if (this._view === "create" && (this._picking || !this._draft)) this._picker.renderGrid();
  }

  // -- editor ----------------------------------------------------------------------

  _renderEditor() {
    const t = this._t;
    const editor = this.shadowRoot.querySelector(".editor");
    if (!this._draft) {
      editor.innerHTML = "";
      this._renderCreate();
      return;
    }
    const editable = this._editable;
    const tool = (mode) =>
      `<button class="mode ${this._mode === mode ? "on" : ""}" data-mode="${mode}" aria-pressed="${this._mode === mode}">${focusIcon(mode, 18)}<span class="btn-text">${escapeHtml(t(`mode_${mode}`))}</span></button>`;
    editor.innerHTML = `
      <div class="ed-head">
        <input class="name" aria-label="${escapeHtml(t("name"))}" placeholder="${escapeHtml(t("name"))}" value="${escapeHtml(this._draft.name)}" ${editable ? "" : "disabled"}>
        <label class="check loop-check" title="${escapeHtml(t("loop_hint"))}"><input type="checkbox" class="loop" ${this._draft.loop ? "checked" : ""} ${editable ? "" : "disabled"}>${escapeHtml(t("loop"))}</label>
        <span class="ed-actions">
          <button class="preview pill"></button>
          ${
            editable
              ? `<button class="save primary pill" ${this._dirty ? "" : "disabled"}>${escapeHtml(t("save"))}</button>`
              : `<button class="make-copy primary pill">${focusIcon("copy", 18)}${escapeHtml(t("make_copy"))}</button>`
          }
          <button class="ed-more icon-pill" title="${escapeHtml(t("more"))}" aria-label="${escapeHtml(t("more"))}">${focusIcon("more", 22)}</button>
        </span>
      </div>
      ${editable ? "" : `<div class="ed-note">${escapeHtml(t("read_only"))}</div>`}
      <div class="card ed-card">
        <div class="ed-tools">
          ${editable ? `<span class="tool-switch" role="group" aria-label="${escapeHtml(t("tool"))}">${tool("points")}${tool("draw")}</span>` : ""}
          <div class="legend"></div>
        </div>
        <div class="hint ed-hint">${escapeHtml(editable ? t(this._mode === "draw" ? "hint_draw" : "hint_points") : "")}</div>
        <div class="plan"></div>
        <div class="lanes"></div>
        <div class="ed-foot"></div>
      </div>`;

    const on = (selector, event, handler) => editor.querySelector(selector)?.addEventListener(event, handler);
    on(".name", "input", (event) => {
      this._draft.name = event.target.value;
      this._changed();
    });
    on(".loop", "change", (event) => {
      this._draft.loop = event.target.checked;
      this._changed();
    });
    on(".save", "click", () => this._save());
    on(".make-copy", "click", () => this._duplicate());
    on(".ed-more", "click", () => this._editMenu());
    on(".preview", "click", () => (this._preview ? this._stopPreview() : this._startPreview()));
    editor.querySelectorAll(".mode").forEach((button) =>
      button.addEventListener("click", () => {
        if (this._mode === button.dataset.mode) return;
        this._mode = button.dataset.mode;
        this._selected = null;
        haptic(6);
        editor.querySelectorAll(".mode").forEach((b) => {
          b.classList.toggle("on", b === button);
          b.setAttribute("aria-pressed", String(b === button));
        });
        editor.querySelector(".ed-hint").textContent = t(this._mode === "draw" ? "hint_draw" : "hint_points");
        this._renderProps();
        this._renderChart();
      })
    );
    editor.querySelector(".legend").addEventListener("click", (event) => {
      const remove = event.target.closest(".remove");
      const chip = event.target.closest(".legend-chip");
      if (remove && chip) {
        event.stopPropagation();
        this._removeTrack(chip.dataset.track);
      } else if (chip) {
        this._setActiveTrack(chip.dataset.track);
      }
    });
    this._renderProps(); // first: the chart takes the height that is left
    this._renderChart();
    this._renderPreviewButton();
    this._updatePlan();
  }

  /** ⋯ in the editor: duplicate, share, delete. */
  async _editMenu() {
    const t = this._t;
    const actions = [
      ["duplicate", "copy", t("duplicate")],
      ["share", "share", t("share")],
      ...(this._editable && this._item ? [["delete", "delete", t("delete")]] : []),
    ];
    const { action } = await openDialog(this.shadowRoot, {
      title: this._draft.name || t("new_name"),
      content: `<div class="add-list">${actions
        .map(([key, glyph, label]) => `<button data-choose="${key}" ${key === "delete" ? 'style="color:var(--error-color, #db4437)"' : ""}>${focusIcon(glyph, 20)}<span>${escapeHtml(label)}</span></button>`)
        .join("")}</div>`,
      actions: [{ id: "cancel", label: t("cancel") }],
      onOpen: (dialog, close) => {
        dialog.querySelector(".add-list").addEventListener("click", (event) => {
          const button = event.target.closest("[data-choose]");
          if (button) close(button.dataset.choose);
        });
      },
    });
    if (action === "duplicate") this._duplicate();
    else if (action === "share") this._shareDialog();
    else if (action === "delete") this._delete();
  }

  /** Phones: full screen and sideways, so drawing gets the whole width. */
  async _landscape() {
    try {
      if (!screen.orientation?.lock) throw new Error("no orientation lock");
      if (!document.fullscreenElement) await this.requestFullscreen({ navigationUI: "hide" });
      await screen.orientation.lock("landscape");
    } catch {
      // iPhones can't turn a page around: ask for a turn of the hand instead
      this._toast(this._t("rotate_hint"));
    }
  }

  /** A phone on its side: scroll the chart card to the top, so it fills the screen. */
  _fitLandscape() {
    if (!window.matchMedia?.(LANDSCAPE_PHONE).matches) return;
    requestAnimationFrame(() => {
      const card = this.shadowRoot.querySelector(".ed-card");
      const main = this.shadowRoot.querySelector("main");
      if (card && main) main.scrollTop = card.offsetTop - 8;
    });
  }

  /** Track order on the chart and in the legend. */
  _tracks() {
    return Object.keys(this._draft?.tracks || {}).sort(
      (a, b) => TRACK_TYPES.indexOf(kindOf(a)) - TRACK_TYPES.indexOf(kindOf(b)) || a.localeCompare(b)
    );
  }

  /** Tracks one could add: every kind, plus the chosen toy's extra motors. */
  _addableTracks() {
    const names = [...TRACK_TYPES];
    for (const output of this._control.map?.outputs || []) {
      if (output.index) names.push(`${output.kind}:${output.index}`);
    }
    const toyTracks = new Set((this._control.map?.outputs || []).map((o) => (o.index ? `${o.kind}:${o.index}` : o.kind)));
    return names
      .filter((name, i) => names.indexOf(name) === i && !(name in this._draft.tracks))
      .map((name) => ({ name, onToy: toyTracks.has(name) }));
  }

  _setActiveTrack(track) {
    if (!this._draft?.tracks[track] || track === this._activeTrack) return;
    this._activeTrack = track;
    this._selected = null;
    this._renderChart();
    this._renderProps();
  }

  _addTrack(track) {
    const end = duration(this._draft);
    const level = isSigned(track) ? 0 : 0.5;
    this._draft.tracks[track] = [
      { t: 0, v: level, i: "linear" },
      { t: end, v: level, i: "linear" },
    ];
    this._activeTrack = track;
    this._selected = null;
    this._changed();
    this._renderChart();
    this._renderProps();
    this._updatePlan();
  }

  _removeTrack(track) {
    if (!this._draft?.tracks[track] || Object.keys(this._draft.tracks).length <= 1) return;
    delete this._draft.tracks[track];
    if (this._selected?.track === track) this._selected = null;
    if (this._activeTrack === track) this._activeTrack = null;
    this._changed();
    this._renderChart();
    this._renderProps();
    this._updatePlan();
  }

  /** Quantiser of the chosen toy for a coarse track (5 steps or fewer), or null. */
  _steps(track) {
    const toy = this._toy();
    const levels = toy?.levels?.[kindOf(track)];
    if (!levels || levels > 5) return null;
    const start = toy.start_level ?? 0;
    const gain = ((toy.intensity ?? 100) / 100) * (toy.power_scale ?? 1);
    return {
      levels,
      // mirrors Toy._final_value: zero stays zero, anything else starts at the start level
      quantize: (value) => {
        const share = Math.min(1, Math.abs(value) * gain);
        if (share < 0.005) return 0;
        return Math.max(1, Math.round((start + (1 - start) * share) * levels));
      },
    };
  }

  /** Show how the draft's tracks land on the chosen toy (channels.py). */
  async _updatePlan() {
    const container = this.shadowRoot.querySelector(".plan");
    const toy = this._toy();
    if (!container || !this._draft || !toy) {
      if (container) container.innerHTML = "";
      return;
    }
    const tracks = Object.keys(this._draft.tracks).sort();
    // always ask: the toy's "Adapt patterns" switch may have changed
    const request = (this._planRequest = (this._planRequest || 0) + 1);
    try {
      this._plan = await this._ws("patterns/plan", { device_id: toy.device_id, tracks });
    } catch (err) {
      this._plan = null;
      console.warn("Pattern Studio: plan", err);
    }
    if (request !== this._planRequest) return; // a newer request is on its way
    const plan = this._plan;
    const target = this.shadowRoot.querySelector(".plan");
    if (!plan || !target) return;
    const t = this._t;
    const chip = (track, text, extra = "") =>
      `<span class="chip ${extra}"><span class="dot" style="background:${trackColor(track)}"></span>${escapeHtml(text)}</span>`;
    const chips = [];
    for (const channel of plan.channels) {
      const vars = { track: this._trackLabel(channel.track).toLowerCase(), output: this._trackLabel(channel.output.endsWith(":0") ? channel.kind : channel.output).toLowerCase() };
      if (channel.mode === "adapted") chips.push(chip(channel.track, t("plan_adapted", vars)));
      if (channel.mode === "derived") chips.push(chip(channel.track, t("plan_derived", vars)));
    }
    for (const track of plan.unused) chips.push(chip(track, t("plan_unused", { track: this._trackLabel(track) }), "unused"));
    const driven = new Set(plan.channels.map((channel) => channel.kind));
    for (const kind of toy.tracks || []) {
      if (!driven.has(kind)) chips.push(chip(kind, t("plan_silent", { output: this._trackLabel(kind) }), "unused"));
    }
    const before = target.offsetHeight;
    target.innerHTML = chips.length ? `<span>${escapeHtml(t("plan_on", { toy: toy.name }))}</span>${chips.join("")}` : "";
    if (target.offsetHeight !== before) this._renderChart(); // the chart keeps filling the screen
  }

  // -- the chart: every track on one grid ------------------------------------------

  /** The chart fills what is left of the screen (a phone on its side: all of it). */
  _chartHeight() {
    const root = this.shadowRoot;
    const narrow = window.matchMedia?.(NARROW).matches;
    const main = root.querySelector("main");
    const lanes = root.querySelector(".lanes");
    if (!main || !lanes || !main.clientHeight) return narrow ? 260 : 340;
    const foot = (root.querySelector(".ed-foot")?.offsetHeight || 52) + 12;
    if (window.matchMedia?.(LANDSCAPE_PHONE).matches) {
      const tools = root.querySelector(".ed-tools")?.offsetHeight || 44;
      return Math.max(140, main.clientHeight - tools - foot - 40);
    }
    const top = lanes.getBoundingClientRect().top - main.getBoundingClientRect().top + main.scrollTop;
    const fill = main.clientHeight - top - foot - 36;
    return Math.round(clamp(fill, narrow ? 240 : 260, narrow ? window.innerHeight * 0.6 : 2000));
  }

  _chartWidth() {
    // the whole pattern fits at zoom 1; zooming widens the chart (scrolls)
    const lanes = this.shadowRoot.querySelector(".lanes");
    const visible = Math.max(280, (lanes?.clientWidth || 600) - 2);
    return Math.round(visible * this._zoom);
  }

  _renderLegend() {
    const legend = this.shadowRoot.querySelector(".legend");
    if (!legend || !this._draft) return;
    const editable = this._editable;
    const tracks = this._tracks();
    const active = this._activeTrack;
    const steps = this._steps(active);
    legend.innerHTML =
      tracks
        .map(
          (track) =>
            `<button class="legend-chip ${track === active ? "active" : ""}" data-track="${escapeHtml(track)}" style="--c:${trackColor(track)}" aria-pressed="${track === active}">
              <span class="dot"></span>${escapeHtml(this._trackLabel(track))}<span class="count">${this._draft.tracks[track].length}</span>
              ${editable && track === active && tracks.length > 1 ? `<span class="remove" role="button" title="${escapeHtml(this._t("remove_track"))}" aria-label="${escapeHtml(this._t("remove_track"))}">×</span>` : ""}
            </button>`
        )
        .join("") + (steps ? `<span class="steps-note">${escapeHtml(this._t("steps_note", { toy: this._toy().name, steps: steps.levels }))}</span>` : "");
    const addable = editable ? this._addableTracks() : [];
    if (addable.length) {
      const select = createSelect({
        className: "add-track small",
        placeholder: `+ ${this._t("add_track")}`,
        ariaLabel: this._t("add_track"),
        options: addable.map(({ name, onToy }) => ({
          value: name,
          label: this._trackLabel(name),
          color: trackColor(name),
          hint: onToy ? "" : this._t("plan_not_on_toy"),
        })),
        onChange: (track) => this._addTrack(track),
      });
      legend.append(select);
    }
  }

  _renderChart(refit = true) {
    const container = this.shadowRoot.querySelector(".lanes");
    if (!container || !this._draft || this._view !== "create") return;
    if (!this._draft.tracks[this._activeTrack]) this._activeTrack = this._tracks()[0] || null;
    this._renderLegend();
    const width = this._chartWidth();
    const height = this._chartHeight();
    const viewMs = Math.max(5000, duration(this._draft) * 1.1);
    this._geometry = { width, height, viewMs };
    const editable = this._editable;
    container.innerHTML = `<svg class="chart ${editable ? this._mode : "readonly"}" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">${this._chartSvg()}</svg>`;
    this._bindChart(container.querySelector("svg.chart"));
    const input = this.shadowRoot.querySelector(".length-input");
    if (input && this.shadowRoot.activeElement !== input) input.value = round(duration(this._draft) / 1000, 2);
    this._drawCursor();
    // the page may still be settling (a view just shown, chips loading): measure once more
    if (refit && !this._drag)
      requestAnimationFrame(() => {
        if (this._geometry && Math.abs(this._chartHeight() - this._geometry.height) > 8) this._renderChart(false);
      });
  }

  _redrawChart(stroke = null) {
    const svg = this.shadowRoot.querySelector("svg.chart");
    if (!svg || !this._geometry) return;
    svg.innerHTML = this._chartSvg(stroke);
    const input = this.shadowRoot.querySelector(".length-input");
    if (input) input.value = round(duration(this._draft) / 1000, 2);
    this.shadowRoot.querySelectorAll(".legend-chip .count").forEach((count) => {
      const track = count.closest(".legend-chip").dataset.track;
      count.textContent = this._draft.tracks[track]?.length ?? "";
    });
    this._drawCursor();
  }

  _y(track, value) {
    const height = this._geometry?.height || this._chartHeight();
    const norm = isSigned(track) ? (value + 1) / 2 : value;
    return CHART_PAD + (1 - norm) * (height - 2 * CHART_PAD - 14);
  }

  _curvePath(track, last) {
    const { width, viewMs } = this._geometry;
    const at = sampler(this._draft.tracks[track]);
    let path = "";
    for (let px = 0; px <= last; px += 2) {
      path += `${px ? "L" : "M"}${px.toFixed(1)} ${this._y(track, at((px / width) * viewMs)).toFixed(1)} `;
    }
    return path;
  }

  _chartSvg(stroke = null) {
    const { width, height, viewMs } = this._geometry;
    const x = (time) => (time / viewMs) * width;
    const seconds = this._t("seconds");
    const tracks = this._tracks();
    const active = this._activeTrack;
    let grid = "";
    const step = viewMs > 1800000 ? 300000 : viewMs > 600000 ? 60000 : viewMs > 120000 ? 10000 : viewMs > 20000 ? 5000 : 1000;
    for (let time = 0; time <= viewMs; time += step) {
      grid += `<line class="grid" x1="${x(time)}" y1="0" x2="${x(time)}" y2="${height}"/>`;
      const label = time >= 60000 ? `${Math.floor(time / 60000)}:${String((time % 60000) / 1000).padStart(2, "0")}` : `${time / 1000} ${seconds}`;
      grid += `<text class="label" x="${x(time) + 3}" y="${height - 4}">${label}</text>`;
    }
    // level guides: 25/50/75 % for the ordinary tracks
    for (const level of [0.25, 0.5, 0.75]) {
      const y = this._y("vibrate", level);
      grid += `<line class="grid level" x1="0" y1="${y}" x2="${width}" y2="${y}"/>`;
    }
    const activeSigned = active && isSigned(active);
    const zeroY = active ? this._y(active, 0) : this._y("vibrate", 0);
    const mid = activeSigned ? `<line class="midline" x1="0" y1="${zeroY}" x2="${width}" y2="${zeroY}"/>` : "";
    const ends = Object.fromEntries(tracks.map((track) => {
      const frames = this._draft.tracks[track];
      return [track, Math.min(width, x(frames.length ? frames[frames.length - 1].t : 0))];
    }));
    // the other tracks: thin and calm, behind; a wide invisible stroke picks them
    const ghosts = tracks
      .filter((track) => track !== active)
      .map((track) => {
        const d = this._curvePath(track, ends[track]);
        return `<path class="hit" data-track="${escapeHtml(track)}" d="${d}"/><path class="curve ghost" stroke="${trackColor(track)}" d="${d}"/>`;
      })
      .join("");
    let front = "";
    if (active) {
      const color = trackColor(active);
      const frames = this._draft.tracks[active];
      const last = ends[active];
      const path = this._curvePath(active, last);
      const gradient = `fill-${active.replace(/[^a-z0-9]/gi, "-")}`;
      const defs = `<defs><linearGradient id="${gradient}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${color}" stop-opacity=".38"/><stop offset="1" stop-color="${color}" stop-opacity=".03"/></linearGradient></defs>`;
      const area = path ? `<path class="area" fill="url(#${gradient})" d="${path} L${last.toFixed(1)} ${zeroY} L0 ${zeroY} Z"/>` : "";
      // coarse outputs (the Max's air pump has 3 steps): show what the toy gets
      const steps = this._steps(active);
      let staircase = "";
      if (steps) {
        let d = "";
        for (let level = 1; level < steps.levels; level++) {
          const y = this._y(active, level / steps.levels).toFixed(1);
          staircase += `<line class="step-guide" x1="0" y1="${y}" x2="${width}" y2="${y}"/>`;
        }
        let previous = null;
        const at = sampler(frames);
        for (let px = 0; px <= last; px += 2) {
          const out = steps.quantize(at((px / width) * viewMs));
          const y = this._y(active, out / steps.levels).toFixed(1);
          d += previous === null ? `M${px} ${y}` : previous !== y ? ` L${px} ${previous} L${px} ${y}` : "";
          previous = y;
        }
        if (previous !== null) d += ` L${last.toFixed(1)} ${previous}`;
        staircase += `<path class="staircase" stroke="${color}" d="${d}"/>`;
      }
      // with many keyframes (recordings, the pack) only the selected point is a handle
      const many = frames.length > 400 && this._zoom < 8;
      const points = this._editable
        ? frames
            .map((frame, index) => {
              const selected = this._selected?.frame === frame;
              if (many && !selected) return "";
              return `<circle class="point ${selected ? "selected" : ""}" fill="${color}" data-index="${index}" cx="${x(frame.t)}" cy="${this._y(active, frame.v)}" r="6"/>`;
            })
            .join("")
        : "";
      const strokePath = stroke?.length
        ? `<path class="stroke" stroke="${color}" d="${stroke.map((p, i) => `${i ? "L" : "M"}${x(p.t).toFixed(1)} ${this._y(active, p.v).toFixed(1)}`).join(" ")}"/>`
        : "";
      front = `${defs}${area}${staircase}<path class="curve" stroke="${color}" d="${path}"/>${points}${strokePath}`;
    }
    const dots = tracks
      .map((track) => `<circle class="cursor-dot" data-track="${escapeHtml(track)}" stroke="${trackColor(track)}" cx="-20" cy="-20" r="${track === active ? 6 : 4.5}"/>`)
      .join("");
    return `${grid}${mid}${ghosts}${front}<line class="cursor" x1="-10" y1="0" x2="-10" y2="${height}"/>${dots}`;
  }

  /** The bar under the chart: length and zoom, or the selected point. */
  _renderProps() {
    const foot = this.shadowRoot.querySelector(".ed-foot");
    if (!foot || !this._draft) return;
    const t = this._t;
    const selected = this._editable ? this._selected : null;
    const zoom = `<span class="cap zoom"><button class="zoom-out" title="${escapeHtml(t("zoom_out"))}" aria-label="${escapeHtml(t("zoom_out"))}">${focusIcon("zoom_out", 18)}</button><button class="zoom-in" title="${escapeHtml(t("zoom_in"))}" aria-label="${escapeHtml(t("zoom_in"))}">${focusIcon("zoom_in", 18)}</button></span>`;
    if (!selected) {
      const lengthS = round(duration(this._draft) / 1000, 2);
      foot.innerHTML = `
        <label class="cap length-cap" title="${escapeHtml(t("length_hint"))}">${focusIcon("timer", 18)}<input class="length-input" type="number" min="0.1" max="${MAX_DURATION_MS / 1000}" step="0.1" value="${lengthS}" aria-label="${escapeHtml(t("length"))}" ${this._editable ? "" : "disabled"}><span>${escapeHtml(t("seconds"))}</span></label>
        ${this._editable ? `<label class="check stretch-label" title="${escapeHtml(t("length_hint"))}"><input type="checkbox" class="stretch" ${this._stretch ? "checked" : ""}>${escapeHtml(t("stretch"))}</label>` : ""}
        <span class="grow"></span>
        <button class="cap rotate" title="${escapeHtml(t("rotate_hint"))}">${focusIcon("rotate", 18)}${escapeHtml(t("rotate"))}</button>
        ${zoom}`;
      foot.querySelector(".length-input").addEventListener("change", (event) => {
        const seconds = Number(event.target.value);
        if (!(seconds > 0)) return;
        setLength(this._draft, seconds * 1000, this._stretch);
        this._selected = null;
        this._changed();
        this._renderChart();
      });
      foot.querySelector(".stretch")?.addEventListener("change", (event) => (this._stretch = event.target.checked));
      foot.querySelector(".rotate").addEventListener("click", () => this._landscape());
    } else {
      const { track, frame } = selected;
      const low = isSigned(track) ? -100 : 0;
      foot.innerHTML = `
        <span class="cap point-cap" style="--c:${trackColor(track)}"><span class="dot"></span>${escapeHtml(this._trackLabel(track))}</span>
        <label class="cap" title="${escapeHtml(t("time"))}">${focusIcon("timer", 18)}<input class="p-time" type="number" min="0" step="0.05" value="${(frame.t / 1000).toFixed(2)}" aria-label="${escapeHtml(t("time"))}"><span>${escapeHtml(t("seconds"))}</span></label>
        <label class="cap" title="${escapeHtml(t("value"))}"><input class="p-value" type="number" min="${low}" max="100" step="1" value="${Math.round(frame.v * 100)}" aria-label="${escapeHtml(t("value"))}"><span>%</span></label>
        <span class="segmented p-interp">${INTERPOLATIONS.map(
          (interp) => `<button class="small ${frame.i === interp ? "on" : ""}" data-interp="${interp}">${escapeHtml(t(`interp_${interp}`))}</button>`
        ).join("")}</span>
        <span class="grow"></span>
        <button class="cap p-delete" title="${escapeHtml(t("delete_point"))}" aria-label="${escapeHtml(t("delete_point"))}">${focusIcon("delete", 18)}</button>
        <button class="cap done">${focusIcon("check", 18)}${escapeHtml(t("done"))}</button>`;
      foot.querySelector(".p-time").addEventListener("change", (event) => {
        frame.t = clamp(Math.round((Number(event.target.value) * 1000) / GRID_MS) * GRID_MS, 0, MAX_DURATION_MS);
        this._sortTrack(track);
        this._changed();
        this._renderChart();
      });
      foot.querySelector(".p-value").addEventListener("change", (event) => {
        frame.v = clamp(Number(event.target.value) / 100, low / 100, 1);
        this._changed();
        this._redrawChart();
      });
      foot.querySelector(".p-interp").addEventListener("click", (event) => {
        const button = event.target.closest("[data-interp]");
        if (!button) return;
        frame.i = button.dataset.interp;
        foot.querySelectorAll("[data-interp]").forEach((b) => b.classList.toggle("on", b === button));
        this._changed();
        this._redrawChart();
      });
      foot.querySelector(".p-delete").addEventListener("click", () => this._deleteSelected());
      foot.querySelector(".done").addEventListener("click", () => {
        this._selected = null;
        this._renderProps();
        this._redrawChart();
      });
    }
    foot.querySelector(".zoom-in")?.addEventListener("click", () => this._setZoom(this._zoom * 1.5));
    foot.querySelector(".zoom-out")?.addEventListener("click", () => this._setZoom(this._zoom / 1.5));
  }

  // -- chart interaction --------------------------------------------------------------

  _pointerToValue(svg, track, event) {
    const rect = svg.getBoundingClientRect();
    const { width, height, viewMs } = this._geometry;
    const px = ((event.clientX - rect.left) / rect.width) * width;
    const py = ((event.clientY - rect.top) / rect.height) * height;
    const time = clamp(Math.round(((px / width) * viewMs) / GRID_MS) * GRID_MS, 0, MAX_DURATION_MS);
    const norm = clamp(1 - (py - CHART_PAD) / (height - 2 * CHART_PAD - 14), 0, 1);
    const value = isSigned(track) ? norm * 2 - 1 : norm;
    return { time, value: Math.round(value * 100) / 100 };
  }

  _bindChart(svg) {
    if (!svg) return;
    svg.addEventListener("pointerdown", (event) => {
      if (event.button !== 0) return;
      // a tap on another curve brings that track to the front
      const hit = event.target.closest("path.hit");
      if (hit) {
        event.preventDefault();
        this._setActiveTrack(hit.dataset.track);
        return;
      }
      const track = this._activeTrack;
      if (!this._editable || !track) return;
      svg.setPointerCapture(event.pointerId);
      event.preventDefault();
      if (this._mode === "draw") {
        const { time, value } = this._pointerToValue(svg, track, event);
        this._drag = { track, pointerId: event.pointerId, stroke: [{ t: time, v: value }] };
        return;
      }
      const frames = this._draft.tracks[track];
      const circle = event.target.closest("circle.point");
      let frame;
      if (circle) {
        frame = frames[Number(circle.dataset.index)];
      } else {
        const { time, value } = this._pointerToValue(svg, track, event);
        frame = { t: time, v: value, i: "linear" };
        frames.push(frame);
        this._sortTrack(track);
        this._changed();
      }
      this._selected = { track, frame };
      this._drag = { track, frame, pointerId: event.pointerId, moved: !circle };
      this._renderProps();
      this._redrawChart();
    });
    svg.addEventListener("pointermove", (event) => {
      const drag = this._drag;
      if (!drag || drag.pointerId !== event.pointerId) return;
      const { time, value } = this._pointerToValue(svg, drag.track, event);
      if (drag.stroke) {
        const lastPoint = drag.stroke[drag.stroke.length - 1];
        if (lastPoint.t === time && lastPoint.v === value) return;
        drag.stroke.push({ t: time, v: value });
        this._redrawChart(drag.stroke);
        return;
      }
      if (time === drag.frame.t && value === drag.frame.v) return;
      drag.frame.t = time;
      drag.frame.v = value;
      drag.moved = true;
      this._sortTrack(drag.track);
      this._redrawChart();
      this._changed();
    });
    const end = (event) => {
      const drag = this._drag;
      if (!drag || drag.pointerId !== event.pointerId) return;
      this._drag = null;
      if (drag.stroke) {
        if (drag.stroke.length > 1) {
          // keep one value per time step (the last), then simplify
          const byTime = new Map(drag.stroke.map((point) => [point.t, point.v]));
          const stroke = [...byTime].map(([time, value]) => ({ t: time, v: value }));
          this._draft.tracks[drag.track] = applyStroke(this._draft.tracks[drag.track], stroke);
          this._changed();
        }
        this._renderChart();
        return;
      }
      this._renderChart();
      this._renderProps();
      if (drag.moved) this._changed();
    };
    svg.addEventListener("pointerup", end);
    svg.addEventListener("pointercancel", end);
    svg.addEventListener("dblclick", (event) => {
      if (this._mode !== "points") return;
      const circle = event.target.closest("circle.point");
      if (!circle || !this._activeTrack) return;
      this._selected = { track: this._activeTrack, frame: this._draft.tracks[this._activeTrack][Number(circle.dataset.index)] };
      this._deleteSelected();
    });
  }

  _sortTrack(track) {
    this._draft.tracks[track].sort((a, b) => a.t - b.t);
  }

  _deleteSelected() {
    const selected = this._selected;
    if (!selected || !this._editable) return;
    const frames = this._draft.tracks[selected.track];
    if (frames.length <= 1) return; // a track keeps at least one point
    frames.splice(frames.indexOf(selected.frame), 1);
    this._selected = null;
    this._changed();
    this._renderChart();
    this._renderProps();
  }

  _handleKey(event) {
    if (!this.isConnected) return;
    if (event.key === "Escape" && this._focus && !this.shadowRoot.querySelector(".dialog-backdrop, .sel-pop")) {
      if (this._selected) {
        this._selected = null;
        this._renderProps();
        this._redrawChart();
      } else if (!this._recorder?.recording) this._goBack();
      return;
    }
    if (this._view !== "create" || !this._selected || !this._editable) return;
    if (this.shadowRoot.querySelector(".dialog-backdrop")) return;
    const path = event.composedPath();
    if (path.some((node) => node instanceof HTMLInputElement || node instanceof HTMLTextAreaElement || node.classList?.contains("sel") || node.classList?.contains("sel-pop"))) return;
    const { frame, track } = this._selected;
    const low = isSigned(track) ? -1 : 0;
    let handled = true;
    if (event.key === "Delete" || event.key === "Backspace") this._deleteSelected();
    else if (event.key === "ArrowLeft") frame.t = Math.max(0, frame.t - GRID_MS);
    else if (event.key === "ArrowRight") frame.t = Math.min(MAX_DURATION_MS, frame.t + GRID_MS);
    else if (event.key === "ArrowUp") frame.v = clamp(round(frame.v + 0.05), low, 1);
    else if (event.key === "ArrowDown") frame.v = clamp(round(frame.v - 0.05), low, 1);
    else handled = false;
    if (!handled) return;
    event.preventDefault();
    if (this._draft.tracks[track]) {
      this._sortTrack(track);
      this._changed();
      this._renderChart();
      this._renderProps();
    }
  }

  /** Ctrl+V of a share code (or a Lovense pattern) anywhere on the panel opens it. */
  _handlePaste(event) {
    if (!this.isConnected || this.shadowRoot.querySelector(".dialog-backdrop")) return;
    if (event.composedPath().some((node) => node instanceof HTMLInputElement || node instanceof HTMLTextAreaElement)) return;
    const text = event.clipboardData?.getData("text")?.trim() || "";
    if (!/^(LWP1:|V:\d+;)/.test(text)) return;
    event.preventDefault();
    this._setView("create");
    this._importDialog(null, text);
  }

  _setZoom(zoom) {
    this._zoom = clamp(zoom, 1, 200);
    this._renderChart();
  }

  // -- library actions -----------------------------------------------------------------

  async _confirmDiscard() {
    if (!this._dirty) return true;
    const t = this._t;
    return confirmDialog(this.shadowRoot, {
      title: t("discard_title"),
      text: t("discard_text", { name: this._draft?.name || "" }),
      confirm: t("discard"),
      cancel: t("cancel"),
      danger: true,
    });
  }

  _openDraft(draft, { item = null, id = null, dirty = false } = {}) {
    this._selectedId = id;
    this._item = item;
    this._draft = draft;
    this._dirty = dirty;
    this._selected = null;
    this._activeTrack = null;
    this._zoom = 1;
    this._picking = false;
    this._renderEditor();
    this._renderCreate();
    this._syncPreview();
  }

  async _select(id) {
    if (id === this._selectedId || !(await this._confirmDiscard())) return;
    try {
      const result = await this._ws("patterns/get", { pattern_id: id });
      const item = this._library.find((entry) => entry.id === id) || result;
      this._openDraft(fromDict(result.pattern), { item, id });
    } catch (err) {
      this._fail(err);
    }
  }

  /** "Edit" in the player's library: open the pattern in Create. */
  async _editFromPlayer(id) {
    this._setView("create");
    if (id === this._selectedId && this._draft) this._showPicker(false);
    else await this._select(id);
  }

  async _newPattern() {
    if (!(await this._confirmDiscard())) return;
    this._mode = "draw"; // «Draw» on the start page: a brush in hand
    this._openDraft(
      {
        name: this._t("new_name"),
        loop: true,
        tags: [],
        tracks: {
          vibrate: [
            { t: 0, v: 0, i: "linear" },
            { t: 2000, v: 1, i: "ease" },
            { t: 4000, v: 0, i: "ease" },
          ],
        },
      },
      { dirty: true }
    );
  }

  _duplicate() {
    if (!this._draft) return;
    const copy = fromDict(toDict(this._draft));
    copy.name = `${this._draft.name} (${this._t("copy_suffix")})`;
    this._openDraft(copy, { dirty: true });
  }

  async _save() {
    try {
      const data = { pattern: toDict(this._draft) };
      if (this._item?.editable) data.pattern_id = this._item.id;
      const item = await this._ws("patterns/save", data);
      this._dirty = false;
      this._selectedId = item.id;
      this._item = item;
      this._draft.name = item.name; // the library may have made it unique
      await this._loadLibrary();
      this._renderEditor();
      this._toast(this._t("saved"));
      return true;
    } catch (err) {
      this._fail(err);
      return false;
    }
  }

  async _delete() {
    if (!this._item?.editable) return;
    const t = this._t;
    const confirmed = await confirmDialog(this.shadowRoot, {
      title: t("delete_title", { name: this._item.name }),
      text: t("delete_text"),
      confirm: t("delete"),
      cancel: t("cancel"),
      danger: true,
    });
    if (!confirmed) return;
    try {
      await this._ws("patterns/delete", { pattern_id: this._item.id });
      if (this._preview) this._stopPreview();
      this._selectedId = null;
      this._item = null;
      this._draft = null;
      this._dirty = false;
      this._selected = null;
      await this._loadLibrary();
      this._renderEditor();
      this._toast(t("deleted"));
    } catch (err) {
      this._fail(err);
    }
  }

  _changed() {
    if (this._editable) this._dirty = true;
    const save = this.shadowRoot.querySelector(".save");
    if (save) save.disabled = !this._dirty;
    this._schedulePreviewSync();
  }

  // -- recording -------------------------------------------------------------------------

  async _openRecorder() {
    // ask about unsaved changes up front, so a long recording is never thrown away
    if (this._recorder || !(await this._confirmDiscard())) return;
    if (this._preview) this._stopPreview();
    const slot = this.shadowRoot.querySelector(".recorder-slot");
    slot.scrollIntoView?.({ block: "start", behavior: "smooth" });
    this._recorder = new Recorder(slot, {
      t: this._t,
      ws: (type, data) => this._ws(type, data),
      deviceId: () => (this._toy()?.connected ? this._toyId : null),
      // one column per output of the toy: its own power, its own track
      channels: () =>
        (this._control.map?.outputs || []).map((output) => {
          const track = output.index ? `${output.kind}:${output.index}` : output.kind;
          return { track, label: this._trackLabel(track) };
        }),
      onError: (err) => this._fail(err),
      onClose: () => {
        this._recorder = null;
        this._renderCreate();
      },
      onDone: (result) => this._recorded(result),
    });
    this._renderCreate();
  }

  async _recorded(result) {
    if (!result) {
      this._toast(this._t("record_empty"));
      return;
    }
    // done recording: straight into the editor with it
    this._recorder?.close();
    const time = new Date().toLocaleTimeString(this._hass?.locale?.language || undefined, {
      hour: "2-digit",
      minute: "2-digit",
    });
    this._openDraft(
      { name: this._t("record_name", { time }), loop: true, tags: [], tracks: result.tracks },
      { dirty: true }
    );
  }

  // -- import -------------------------------------------------------------------------------

  async _importDialog(file = null, text = "") {
    const t = this._t;
    let chosen = file;
    let mode = "speed";
    const zoneHtml = (picked) =>
      picked
        ? `<span class="dz-icon">${focusIcon("file", 26)}</span><strong>${escapeHtml(picked.name)}</strong><span class="dz-sub">${escapeHtml(t("import_change"))}</span>`
        : `<span class="dz-icon">${focusIcon("upload", 26)}</span><strong>${escapeHtml(t("import_drop"))}</strong><span class="dz-sub">${escapeHtml(t("import_drop_sub"))}</span>`;
    const content = `
      <input type="file" class="file-input" accept="${IMPORT_ACCEPT}" hidden>
      <div class="dropzone ${chosen ? "has-file" : ""}" role="button" tabindex="0">${zoneHtml(chosen)}</div>
      <div class="or">${escapeHtml(t("or"))}</div>
      <textarea class="paste" spellcheck="false" placeholder="${escapeHtml(t("import_paste"))}">${escapeHtml(text)}</textarea>
      ${this._isAdmin ? `<input class="url" type="url" placeholder="${escapeHtml(t("import_url"))}" style="margin-top:10px">` : ""}
      <label class="field">${escapeHtml(t("name"))}</label>
      <input class="import-name" placeholder="${escapeHtml(t("import_name_hint"))}">
      <div class="funscript-mode" hidden>
        <label class="field">${escapeHtml(t("import_mode"))}</label>
        <span class="segmented wide">
          <button data-fmode="speed" class="on">${escapeHtml(t("mode_speed"))}</button>
          <button data-fmode="position">${escapeHtml(t("mode_position"))}</button>
        </span>
        <div class="seg-hint">${escapeHtml(t("import_mode_hint"))}</div>
      </div>`;
    let imported = null;
    const { action } = await openDialog(this.shadowRoot, {
      title: t("import_title"),
      content,
      actions: [
        { id: "cancel", label: t("cancel") },
        { id: "import", label: t("import_button"), kind: "primary" },
      ],
      onOpen: (dialog) => {
        const input = dialog.querySelector(".file-input");
        const zone = dialog.querySelector(".dropzone");
        const modeBox = dialog.querySelector(".funscript-mode");
        // the funscript question only when a funscript is in sight
        const updateMode = () => {
          const pasted = dialog.querySelector(".paste").value;
          const url = dialog.querySelector(".url")?.value || "";
          modeBox.hidden = !(/\.funscript$/i.test(chosen?.name || "") || /\.funscript(\?|$)/i.test(url) || pasted.includes('"actions"'));
        };
        const pick = (picked) => {
          chosen = picked;
          zone.innerHTML = zoneHtml(picked);
          zone.classList.add("has-file");
          updateMode();
        };
        zone.addEventListener("click", () => input.click());
        zone.addEventListener("keydown", (event) => (event.key === "Enter" || event.key === " ") && input.click());
        zone.addEventListener("dragover", (event) => event.preventDefault());
        zone.addEventListener("drop", (event) => {
          event.preventDefault();
          event.stopPropagation();
          if (event.dataTransfer?.files?.[0]) pick(event.dataTransfer.files[0]);
        });
        input.addEventListener("change", () => input.files[0] && pick(input.files[0]));
        dialog.addEventListener("input", updateMode);
        modeBox.addEventListener("click", (event) => {
          const button = event.target.closest("[data-fmode]");
          if (!button) return;
          mode = button.dataset.fmode;
          modeBox.querySelectorAll("[data-fmode]").forEach((b) => b.classList.toggle("on", b === button));
        });
        updateMode();
      },
      validate: async (dialog) => {
        const url = dialog.querySelector(".url")?.value.trim();
        const pasted = dialog.querySelector(".paste").value.trim();
        const name = dialog.querySelector(".import-name").value.trim() || undefined;
        try {
          if (chosen) {
            imported = await this._ws("patterns/import", {
              content: await chosen.text(),
              filename: chosen.name,
              name,
              funscript_mode: mode,
            });
          } else if (pasted) {
            imported = await this._ws("patterns/import", { content: pasted, name, funscript_mode: mode });
          } else if (url) {
            imported = await this._ws("patterns/fetch", { url, name, funscript_mode: mode });
          } else {
            return t("import_nothing");
          }
        } catch (err) {
          return err?.message || t("error");
        }
        return "";
      },
    });
    if (action !== "import" || !imported) return;
    if (!(await this._confirmDiscard())) return;
    this._openDraft(fromDict(imported.pattern), { dirty: true });
    this._toast(t("imported", { name: imported.pattern.name }));
  }

  // -- audio ------------------------------------------------------------------------------------

  /** From audio: first the song, then — beside its curve — the sliders and the track. */
  async _audioDialog() {
    const t = this._t;
    const audio = await import("./studio-audio.js");
    let decoded = null;
    let fileName = "";
    let track = "vibrate";
    const sliders = [
      ["gain", t("audio_gain"), t("audio_gain_hint"), 50, 300, 100],
      ["floor", t("audio_floor"), t("audio_floor_hint"), 0, 60, 10],
      ["smooth", t("audio_smooth"), t("audio_smooth_hint"), 0, 95, 50],
    ];
    const zoneHtml = (title, sub = t("audio_file_sub")) =>
      `<span class="dz-icon">${focusIcon("music", 26)}</span><strong>${escapeHtml(title)}</strong><span class="dz-sub">${escapeHtml(sub)}</span>`;
    const tracks = TRACK_TYPES.filter((kind) => !isSigned(kind));
    const content = `
      <input type="file" class="audio-input" accept="audio/*" hidden>
      <div class="audio-step1">
        <p class="hint" style="margin-top:0">${escapeHtml(t("audio_hint"))}</p>
        <div class="dropzone" role="button" tabindex="0">${zoneHtml(t("audio_file"))}</div>
      </div>
      <div class="audio-step2" hidden>
        <div class="audio-file"><span class="dz-icon small">${focusIcon("music", 18)}</span><span class="audio-name"></span><button class="small audio-other">${escapeHtml(t("audio_other"))}</button></div>
        <div class="audio-grid">
          <div class="audio-chart"><svg class="audio-curve" viewBox="0 0 600 200" preserveAspectRatio="none"></svg><div class="audio-axis"><span>0:00</span><span class="audio-end"></span></div></div>
          <div class="audio-controls">
            <label class="field">${escapeHtml(t("audio_track"))}</label>
            <div class="track-chips">${tracks
              .map((kind) => `<button class="${kind === track ? "on" : ""}" data-track="${kind}" style="--c:${trackColor(kind)}"><span class="dot"></span>${escapeHtml(t(`track_${kind}`))}</button>`)
              .join("")}</div>
            ${sliders
              .map(
                ([key, label, hint, min, max, value]) =>
                  `<div class="audio-slider"><div class="audio-label"><span>${escapeHtml(label)}<small>${escapeHtml(hint)}</small></span><b class="audio-${key}-out">${value}%</b></div><input type="range" class="rng audio-${key}" min="${min}" max="${max}" step="5" value="${value}" aria-label="${escapeHtml(label)}"></div>`
              )
              .join("")}
          </div>
        </div>
      </div>`;
    let frames = null;
    const { action } = await openDialog(this.shadowRoot, {
      title: t("audio_title"),
      content,
      actions: [
        { id: "cancel", label: t("cancel") },
        { id: "create", label: t("audio_create"), kind: "primary" },
      ],
      onOpen: (dialog) => {
        const input = dialog.querySelector(".audio-input");
        const zone = dialog.querySelector(".dropzone");
        const curve = dialog.querySelector(".audio-curve");
        const create = dialog.querySelector('[data-action="create"]');
        create.disabled = true;
        const options = () => ({
          gain: Number(dialog.querySelector(".audio-gain").value) / 100,
          floor: Number(dialog.querySelector(".audio-floor").value) / 100,
          smooth: Number(dialog.querySelector(".audio-smooth").value) / 100,
        });
        const redraw = () => {
          for (const [key] of sliders) {
            const slider = dialog.querySelector(`.audio-${key}`);
            slider.style.setProperty("--fill", `${((slider.value - slider.min) / (slider.max - slider.min)) * 100}%`);
            dialog.querySelector(`.audio-${key}-out`).textContent = `${slider.value}%`;
          }
          if (!decoded) return;
          frames = audio.envelopeToFrames(decoded.envelope, options());
          const end = frames[frames.length - 1]?.t || 1;
          const color = trackColor(track);
          dialog.querySelectorAll(".audio-slider .rng").forEach((slider) => slider.style.setProperty("--c", color));
          const path = frames.map((f, i) => `${i ? "L" : "M"}${((f.t / end) * 600).toFixed(1)} ${(194 - f.v * 186).toFixed(1)}`).join(" ");
          curve.innerHTML = `<defs><linearGradient id="audio-fill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${color}" stop-opacity=".4"/><stop offset="1" stop-color="${color}" stop-opacity=".04"/></linearGradient></defs><path d="${path} L600 196 L0 196 Z" fill="url(#audio-fill)"/><path d="${path}" fill="none" stroke="${color}" stroke-width="2" vector-effect="non-scaling-stroke"/>`;
        };
        const load = async (file) => {
          fileName = file.name.replace(/\.[^.]+$/, "");
          zone.innerHTML = zoneHtml(t("audio_decoding"), file.name);
          try {
            decoded = await audio.decodeEnvelope(file);
          } catch (err) {
            console.error(err);
            decoded = null;
            zone.innerHTML = zoneHtml(t("audio_failed"));
            return;
          }
          // step two: the curve, with everything that shapes it beside it
          dialog.querySelector(".audio-step1").hidden = true;
          dialog.querySelector(".audio-step2").hidden = false;
          dialog.classList.add("wide");
          dialog.querySelector(".audio-name").textContent = file.name;
          dialog.querySelector(".audio-end").textContent = `${Math.floor(decoded.durationMs / 60000)}:${String(Math.round((decoded.durationMs % 60000) / 1000)).padStart(2, "0")}`;
          create.disabled = false;
          redraw();
        };
        zone.addEventListener("click", () => input.click());
        zone.addEventListener("keydown", (event) => (event.key === "Enter" || event.key === " ") && input.click());
        zone.addEventListener("dragover", (event) => event.preventDefault());
        zone.addEventListener("drop", (event) => {
          event.preventDefault();
          event.stopPropagation();
          if (event.dataTransfer?.files?.[0]) load(event.dataTransfer.files[0]);
        });
        input.addEventListener("change", () => input.files[0] && load(input.files[0]));
        dialog.querySelector(".audio-other").addEventListener("click", () => input.click());
        dialog.querySelector(".track-chips").addEventListener("click", (event) => {
          const button = event.target.closest("[data-track]");
          if (!button) return;
          track = button.dataset.track;
          dialog.querySelectorAll("[data-track]").forEach((b) => b.classList.toggle("on", b === button));
          redraw();
        });
        dialog.addEventListener("input", redraw);
        redraw();
      },
      validate: () => (frames && frames.length > 1 ? "" : t("audio_failed")),
    });
    if (action !== "create" || !frames) return;
    if (!(await this._confirmDiscard())) return;
    this._openDraft(
      { name: fileName || t("new_name"), loop: false, tags: ["audio"], tracks: { [track]: frames } },
      { dirty: true }
    );
  }

  // -- share ------------------------------------------------------------------------------------

  async _shareDialog() {
    if (!this._draft) return;
    const t = this._t;
    const pattern = toDict(this._draft);
    let code = "";
    let lovense = "";
    try {
      [code, lovense] = await Promise.all([
        this._ws("patterns/convert", { pattern, format: "share_code" }).then((r) => r.content),
        this._ws("patterns/convert", { pattern, format: "lovense" }).then((r) => r.content),
      ]);
    } catch (err) {
      this._fail(err);
      return;
    }
    const content = `
      <label class="field">${escapeHtml(t("share_code"))}</label>
      <textarea class="code" readonly>${escapeHtml(code)}</textarea>
      <p class="hint">${escapeHtml(t("share_code_hint"))}</p>
      <label class="field">${escapeHtml(t("lovense_pattern"))}</label>
      <textarea class="lovense" readonly style="min-height:50px">${escapeHtml(lovense)}</textarea>`;
    await openDialog(this.shadowRoot, {
      title: t("share_title", { name: this._draft.name }),
      content,
      actions: [
        { id: "json", label: t("download_json") },
        { id: "funscript", label: t("download_funscript") },
        { id: "copy", label: t("copy"), kind: "primary" },
        { id: "cancel", label: t("close") },
      ],
      validate: async (dialog, action) => {
        if (action === "copy") {
          await this._copy(dialog.querySelector(".code"));
          this._toast(t("copied"));
          return true;
        }
        try {
          if (action === "json") this._download(`${this._draft.name}.json`, JSON.stringify(pattern, null, 1));
          if (action === "funscript") {
            const result = await this._ws("patterns/convert", { pattern, format: "funscript" });
            this._download(`${this._draft.name}.funscript`, result.content);
          }
        } catch (err) {
          return err?.message || t("error");
        }
        return true;
      },
    });
  }

  async _copy(textarea) {
    try {
      await navigator.clipboard.writeText(textarea.value);
    } catch {
      // http:// pages have no clipboard API: select the text instead
      textarea.select();
      document.execCommand?.("copy");
    }
  }

  _download(name, text) {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([text], { type: "application/json" }));
    link.download = name.replace(/[\\/:*?"<>|]+/g, "_");
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }

  /** Emergency stop: every toy, whatever drives it. */
  async _stopAll() {
    this._recorder?.close();
    this._endPreview();
    try {
      await this._hass.callService(DOMAIN, "stop_all", {});
      this._toast(this._t("stopped_all"));
    } catch (err) {
      this._fail(err);
    }
  }

  // -- preview on a toy ---------------------------------------------------------------------

  _cursorMs() {
    const preview = this._preview;
    if (!preview) return null;
    const elapsed = ((performance.now() - preview.startPerf) * preview.tempo) / 100;
    const position = preview.startPos + elapsed;
    if (preview.loop) return position % preview.duration;
    return Math.min(position, preview.duration);
  }

  async _startPreview(position = 0) {
    if (!this._draft || !this._toyId) return;
    this._recorder?.close();
    const deviceId = this._toyId;
    try {
      const result = await this._ws("patterns/preview", {
        device_id: deviceId,
        pattern: toDict(this._draft),
        position_ms: position,
      });
      this._preview = {
        deviceId,
        startPerf: performance.now(),
        startPos: result.position_ms,
        tempo: result.tempo,
        duration: result.duration_ms,
        loop: this._draft.loop,
      };
      clearTimeout(this._previewTimer);
      this._previewTimer = setTimeout(() => {
        this._endPreview();
        this._toast(this._t("preview_stopped"));
      }, PREVIEW_LIMIT_MS);
      if (!this._raf) this._tick();
    } catch (err) {
      this._fail(err);
      this._endPreview();
    }
    this._renderPreviewButton();
  }

  _schedulePreviewSync() {
    if (!this._preview) return;
    clearTimeout(this._previewSync);
    this._previewSync = setTimeout(() => this._syncPreview(), PREVIEW_DEBOUNCE_MS);
  }

  _syncPreview() {
    if (!this._preview || !this._draft) return;
    this._startPreview(this._cursorMs() || 0);
  }

  async _stopPreview() {
    const preview = this._preview;
    this._endPreview();
    if (preview) {
      try {
        await this._ws("patterns/preview_stop", { device_id: preview.deviceId });
      } catch (err) {
        this._fail(err);
      }
    }
  }

  _endPreview() {
    this._preview = null;
    clearTimeout(this._previewTimer);
    clearTimeout(this._previewSync);
    if (this._raf) cancelAnimationFrame(this._raf);
    this._raf = null;
    this._drawCursor();
    this._renderPreviewButton();
  }

  _tick() {
    this._drawCursor();
    const preview = this._preview;
    if (preview && !preview.loop && this._cursorMs() >= preview.duration) {
      this._endPreview();
      return;
    }
    this._raf = this._preview ? requestAnimationFrame(() => this._tick()) : null;
  }

  _drawCursor() {
    const position = this._cursorMs();
    const geometry = this._geometry;
    const svg = this.shadowRoot.querySelector("svg.chart");
    if (!svg) return;
    const x = position == null || !geometry ? -10 : (position / geometry.viewMs) * geometry.width;
    const line = svg.querySelector("line.cursor");
    line?.setAttribute("x1", x);
    line?.setAttribute("x2", x);
    // a glowing dot rides on each curve at the playing position
    svg.querySelectorAll("circle.cursor-dot").forEach((dot) => {
      const frames = this._draft?.tracks[dot.dataset.track];
      if (position == null || !frames) {
        dot.setAttribute("cx", -20);
        return;
      }
      dot.setAttribute("cx", x);
      dot.setAttribute("cy", this._y(dot.dataset.track, sample(frames, position)));
    });
  }
}

if (!customElements.get("lovense-pattern-studio")) {
  customElements.define("lovense-pattern-studio", LovensePatternStudio);
}
