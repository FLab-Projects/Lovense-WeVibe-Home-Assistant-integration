// Focus mode: while a pattern is being drawn or recorded, Pattern Studio
// hides everything that is not needed for it — the mode switcher, the
// theme and lock buttons — and shows a back arrow on the left of the
// toolbar, like Home Assistant's own sub-pages. Styles and icons for the
// editor, the import and audio dialogs live here.

const PATHS = {
  back: "M20,11V13H8L13.5,18.5L12.08,19.92L4.16,12L12.08,4.08L13.5,5.5L8,11H20Z",
  timer:
    "M12,20A8,8 0 0,0 20,12A8,8 0 0,0 12,4A8,8 0 0,0 4,12A8,8 0 0,0 12,20M12,2A10,10 0 0,1 22,12A10,10 0 0,1 12,22C6.47,22 2,17.5 2,12A10,10 0 0,1 12,2M12.5,7V12.25L17,14.92L16.25,16.15L11,13V7H12.5Z",
  pencil:
    "M20.71,7.04C21.1,6.65 21.1,6 20.71,5.63L18.37,3.29C18,2.9 17.35,2.9 16.96,3.29L15.12,5.12L18.87,8.87M3,17.25V21H6.75L17.81,9.93L14.06,6.18L3,17.25Z",
  more: "M12,16A2,2 0 0,1 14,18A2,2 0 0,1 12,20A2,2 0 0,1 10,18A2,2 0 0,1 12,16M12,10A2,2 0 0,1 14,12A2,2 0 0,1 12,14A2,2 0 0,1 10,12A2,2 0 0,1 12,10M12,4A2,2 0 0,1 14,6A2,2 0 0,1 12,8A2,2 0 0,1 10,6A2,2 0 0,1 12,4Z",
  copy: "M19,21H8V7H19M19,5H8A2,2 0 0,0 6,7V21A2,2 0 0,0 8,23H19A2,2 0 0,0 21,21V7A2,2 0 0,0 19,5M16,1H4A2,2 0 0,0 2,3V17H4V3H16V1Z",
  share:
    "M18,16.08C17.24,16.08 16.56,16.38 16.04,16.85L8.91,12.7C8.96,12.47 9,12.24 9,12C9,11.76 8.96,11.53 8.91,11.3L15.96,7.19C16.5,7.69 17.21,8 18,8A3,3 0 0,0 21,5A3,3 0 0,0 18,2A3,3 0 0,0 15,5C15,5.24 15.04,5.47 15.09,5.7L8.04,9.81C7.5,9.31 6.79,9 6,9A3,3 0 0,0 3,12A3,3 0 0,0 6,15C6.79,15 7.5,14.69 8.04,14.19L15.16,18.34C15.11,18.55 15.08,18.77 15.08,19C15.08,20.61 16.39,21.91 18,21.91C19.61,21.91 20.92,20.61 20.92,19A2.92,2.92 0 0,0 18,16.08Z",
  delete: "M19,4H15.5L14.5,3H9.5L8.5,4H5V6H19M6,19A2,2 0 0,0 8,21H16A2,2 0 0,0 18,19V7H6V19Z",
  play: "M8,5.14V19.14L19,12.14L8,5.14Z",
  stop: "M18,18H6V6H18V18Z",
  check: "M21,7L9,19L3.5,13.5L4.91,12.09L9,16.17L19.59,5.59L21,7Z",
  rotate:
    "M16.48,2.52C19.75,4.07 22.09,7.24 22.45,11H23.95C23.44,4.84 18.29,0 12,0L11.34,0.03L15.15,3.84L16.48,2.52M10.23,1.75C9.64,1.16 8.69,1.16 8.11,1.75L1.75,8.11C1.16,8.7 1.16,9.65 1.75,10.23L13.77,22.25C14.36,22.84 15.31,22.84 15.89,22.25L22.25,15.89C22.84,15.3 22.84,14.35 22.25,13.77L10.23,1.75M14.83,21.19L2.81,9.17L9.17,2.81L21.19,14.83L14.83,21.19M7.52,21.48C4.25,19.94 1.91,16.76 1.55,13H0.05C0.56,19.16 5.71,24 12,24L12.66,23.97L8.85,20.16L7.52,21.48Z",
  upload: "M9,16V10H5L12,3L19,10H15V16H9M5,20V18H19V20H5Z",
  file: "M14,2H6A2,2 0 0,0 4,4V20A2,2 0 0,0 6,22H18A2,2 0 0,0 20,20V8L14,2M18,20H6V4H13V9H18V20Z",
  music: "M12,3V12.26C11.5,12.09 11,12 10.5,12C8,12 6,14 6,16.5C6,19 8,21 10.5,21C13,21 15,19 15,16.5V6H19V3H12Z",
  zoom_in: "M19,13H13V19H11V13H5V11H11V5H13V11H19V13Z",
  zoom_out: "M19,13H5V11H19V13Z",
};

// the two tools are drawn rather than filled
const STROKES = {
  points: `<polyline points="3,18 9,9 15,14 21,5" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/><circle cx="3" cy="18" r="2.6"/><circle cx="9" cy="9" r="2.6"/><circle cx="15" cy="14" r="2.6"/><circle cx="21" cy="5" r="2.6"/>`,
  draw: `<path d="M3 17 C 6 6, 9 6, 11 12 S 16 19, 21 7" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/>`,
};

export function focusIcon(name, size = 20) {
  const body = STROKES[name] || `<path d="${PATHS[name]}"/>`;
  return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">${body}</svg>`;
}

export const FOCUS_STYLE = `
/* -- focus mode: only what the pattern needs -- */
.toolbar .back-button { flex: none; }
:host(.focus) .toolbar .menu, :host(.focus) .toolbar .logo, :host(.focus) .toolbar .palette, :host(.focus) .toolbar .lock-button { display: none !important; }
:host(.focus) .modes { display: none !important; }
:host(.focus) main { padding-top: 16px; display: flex; flex-direction: column; }
/* the work takes the whole window: no page to scroll */
:host(.focus) .content { max-width: none; width: 100%; flex: 1 0 auto; display: flex; flex-direction: column; }
:host(.focus) .view-create { flex: 1; display: flex; flex-direction: column; min-height: 0; }
:host(.focus-record) .recorder-slot { flex: 1; display: flex; flex-direction: column; min-height: 0; }
.pill { border-radius: 999px; height: 40px; padding: 0 16px; display: inline-flex; align-items: center; gap: 8px; }
.icon-pill { border-radius: 999px; width: 40px; height: 40px; padding: 0; display: inline-flex; align-items: center; justify-content: center; }
.cap { display: inline-flex; align-items: center; gap: 6px; height: 36px; padding: 0 12px; border-radius: 999px; background: var(--secondary-background-color); border: 1px solid transparent; color: var(--primary-text-color); font-size: 13px; white-space: nowrap; }
.cap input { height: 28px; border: none; background: transparent; padding: 0 2px; width: 64px; text-align: right; font-variant-numeric: tabular-nums; box-shadow: none !important; }
.cap input:focus { outline: none; }
.cap:focus-within { border-color: var(--primary-color); }
.cap svg { flex: none; color: var(--secondary-text-color); }
button.cap { cursor: pointer; }
button.cap:hover:not(:disabled) { background: color-mix(in srgb, var(--primary-color) 10%, var(--secondary-background-color)); border-color: transparent; }
.cap.zoom { padding: 0 3px; gap: 2px; }
.cap.zoom button { width: 30px; height: 30px; padding: 0; border: none; border-radius: 50%; background: transparent; display: inline-flex; align-items: center; justify-content: center; }
.cap.zoom button:hover:not(:disabled) { background: var(--card-background-color); }

/* the editor */
.ed-head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; }
.ed-head .name { flex: 1 1 220px; min-width: 0; height: 44px; border-radius: 999px; padding: 0 20px; font-size: 16px; font-weight: 500; background: var(--card-background-color); box-shadow: var(--soft-shadow); }
.ed-head .loop-check { height: 44px; padding: 0 14px 0 8px; border-radius: 999px; background: var(--card-background-color); border: 1px solid var(--divider-color); }
.ed-actions { display: inline-flex; align-items: center; gap: 8px; margin-left: auto; }
.ed-actions .pill, .ed-actions .icon-pill { height: 44px; font-size: 14px; }
.ed-actions .icon-pill { width: 44px; }
.ed-actions .preview.active { background: #E24B4A; border-color: #E24B4A; color: white; }
.ed-note { display: flex; align-items: center; gap: 10px; padding: 10px 16px; margin-bottom: 12px; border-radius: 999px; font-size: 13px; background: color-mix(in srgb, var(--accent-a) 10%, var(--card-background-color)); color: var(--primary-text-color); }
.ed-card { padding: 14px 14px 10px; border-radius: 24px; }
.ed-tools { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.ed-tools .legend { margin: 0; flex: 1; min-width: 0; }
.tool-switch { display: inline-flex; padding: 4px; gap: 2px; border-radius: 999px; background: var(--secondary-background-color); flex: none; }
.tool-switch button { height: 34px; border: none; border-radius: 999px; padding: 0 14px; background: transparent; display: inline-flex; align-items: center; gap: 6px; color: var(--secondary-text-color); }
.tool-switch button.on { background: var(--card-background-color); color: var(--primary-color); box-shadow: 0 1px 4px rgba(0, 0, 0, .15); font-weight: 500; }
.tool-switch button:hover:not(.on):not(:disabled) { background: transparent; color: var(--primary-text-color); }
.ed-hint { margin: 8px 4px 0; }
.ed-card .plan { margin: 8px 2px 0; }
.ed-card .lanes { margin-top: 10px; }
.ed-foot { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; min-height: 52px; padding-top: 8px; }
.ed-foot .grow { flex: 1; min-width: 0; }
.ed-foot .point-cap { --c: var(--primary-color); font-weight: 500; background: color-mix(in srgb, var(--c) 14%, var(--card-background-color)); }
.ed-foot .point-cap .dot { width: 10px; height: 10px; background: var(--c); }
.ed-foot .cap input.p-value { width: 44px; }
.ed-foot .segmented { height: 36px; align-items: center; }
.ed-foot .done { color: var(--primary-color); font-weight: 500; }
.ed-foot .rotate { display: none; }
.ed-foot .p-delete svg { color: var(--error-color, #db4437); }
@media (max-width: 640px) {
  :host(.focus) main { padding-bottom: calc(20px + env(safe-area-inset-bottom)); }
  .ed-head .name { flex-basis: 100%; }
  .ed-head .loop-check { padding-right: 12px; }
  .ed-actions .preview .btn-text { display: none; }
  .ed-actions .preview { width: 44px; padding: 0; justify-content: center; }
  .tool-switch { width: 100%; }
  .tool-switch button { flex: 1; justify-content: center; }
  .ed-tools .legend { flex-basis: 100%; }
  .ed-foot .cap { height: 34px; padding: 0 10px; }
  .ed-foot .cap input { width: 52px; }
  .ed-foot .stretch-label { font-size: 13px; }
  .ed-foot .p-interp button { padding: 0 8px; }
}
@media (max-width: 640px) and (orientation: portrait) { .ed-foot .rotate { display: inline-flex; } }
/* a phone on its side: the chart takes the whole screen */
@media (max-height: 500px) and (orientation: landscape) {
  :host(.focus-edit) .toolbar { height: 44px; }
  :host(.focus-edit) .body { height: calc(100% - 44px); }
  :host(.focus-edit) main { padding: 8px 10px; }
  :host(.focus-edit) .ed-hint, :host(.focus-edit) .ed-card .plan { display: none; }
  :host(.focus-edit) .ed-card { padding: 8px 10px 4px; margin-bottom: 8px; }
  :host(.focus-edit) .ed-card .lanes { margin-top: 6px; }
  :host(.focus-edit) .ed-foot { min-height: 44px; padding-top: 4px; }
  :host(.focus-edit) .ed-tools { flex-wrap: nowrap; }
  :host(.focus-edit) .tool-switch { width: auto; }
  :host(.focus-edit) .tool-switch .btn-text { display: none; }
  :host(.focus-edit) .ed-tools .legend { flex: 1 1 auto; flex-wrap: nowrap; overflow-x: auto; scrollbar-width: none; }
  :host(.focus-edit) .ed-tools .legend > * { flex: none; }
}

/* import and audio dialogs */
.dialog .dropzone { display: grid; justify-items: center; gap: 6px; padding: 22px 16px; border-radius: 20px; border-width: 2px; }
.dialog .dropzone .dz-icon { width: 52px; height: 52px; border-radius: 16px; display: inline-flex; align-items: center; justify-content: center; color: white; background: linear-gradient(135deg, var(--accent-a), var(--accent-b)); box-shadow: 0 6px 18px color-mix(in srgb, var(--accent-a) 35%, transparent); margin-bottom: 4px; }
.dialog .dropzone strong { font-weight: 500; color: var(--primary-text-color); }
.dialog .dropzone .dz-sub { font-size: 12px; }
.dialog .dropzone.has-file .dz-icon { background: #1D9E75; box-shadow: 0 6px 18px rgba(29, 158, 117, .35); }
.dialog .or { display: flex; align-items: center; gap: 12px; margin: 14px 0 10px; font-size: 12px; color: var(--secondary-text-color); }
.dialog .or::before, .dialog .or::after { content: ""; flex: 1; border-top: 1px solid var(--divider-color); }
.dialog textarea.paste { min-height: 56px; border-radius: 16px; padding: 10px 14px; }
.dialog input.url, .dialog input.import-name { height: 42px; border-radius: 999px; padding: 0 16px; }
.dialog .import-name { margin-top: 0; }
.dialog .segmented.wide { display: flex; width: 100%; }
.dialog .segmented.wide button { flex: 1; height: 34px; }
.dialog .seg-hint { font-size: 12px; color: var(--secondary-text-color); margin-top: 6px; line-height: 1.4; }
.dialog .track-chips { display: flex; flex-wrap: wrap; gap: 6px; }
.dialog .track-chips button { --c: var(--primary-color); height: 34px; border-radius: 999px; display: inline-flex; align-items: center; gap: 8px; }
.dialog .track-chips button .dot { background: var(--c); }
.dialog .track-chips button.on { border-color: var(--c); background: color-mix(in srgb, var(--c) 14%, var(--card-background-color)); font-weight: 500; }
.dialog.wide { width: min(940px, 100%); }
.audio-file { display: flex; align-items: center; gap: 10px; margin-bottom: 14px; }
.audio-file .audio-name { flex: 1; min-width: 0; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dz-icon.small { width: 32px; height: 32px; border-radius: 10px; display: inline-flex; align-items: center; justify-content: center; color: white; background: linear-gradient(135deg, var(--accent-a), var(--accent-b)); flex: none; }
.audio-other { border-radius: 999px; }
.audio-grid { display: grid; grid-template-columns: minmax(0, 1.6fr) minmax(240px, 1fr); gap: 20px; align-items: stretch; }
.audio-chart { display: grid; grid-template-rows: 1fr auto; gap: 4px; min-height: 240px; }
.audio-curve { width: 100%; height: 100%; min-height: 220px; border-radius: 18px; background: var(--secondary-background-color); display: block; }
.audio-axis { display: flex; justify-content: space-between; font-size: 11px; color: var(--secondary-text-color); padding: 0 6px; }
.audio-controls { display: grid; gap: 14px; align-content: start; }
.audio-controls .field { margin: 0 0 -6px; }
.audio-label { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; }
.audio-label span { display: grid; font-size: 14px; }
.audio-label small { font-size: 11px; color: var(--secondary-text-color); }
.audio-label b { font-weight: 500; font-variant-numeric: tabular-nums; color: var(--secondary-text-color); }
@media (max-width: 720px) { .audio-grid { grid-template-columns: minmax(0, 1fr); } .audio-chart { min-height: 160px; } .audio-curve { min-height: 150px; } }

/* the start page: back to the pattern you left */
.picker-head .resume { --c: var(--accent-a); height: 40px; border-radius: 999px; padding: 0 16px 0 12px; display: inline-flex; align-items: center; gap: 8px; max-width: 50%; border-color: color-mix(in srgb, var(--c) 45%, var(--divider-color)); background: color-mix(in srgb, var(--c) 8%, var(--card-background-color)); }
.picker-head .resume span { overflow: hidden; text-overflow: ellipsis; }
.picker-head .resume .unsaved { width: 8px; height: 8px; border-radius: 50%; background: #EF9F27; flex: none; }
@media (max-width: 640px) { .picker-head .resume { max-width: 60%; } }
`;
