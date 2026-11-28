// Pattern Studio for the Lovense & WeVibe integration.
//
// A plain web component (no build step, no dependencies). Home Assistant
// passes `hass`, `narrow`, `route` and `panel`; everything else goes through
// the integration's WebSocket commands (lovense_wevibe/patterns/*, /toys).
// Modules: studio-model (pattern math), studio-strings (RU/EN),
// studio-dialogs (in-panel dialogs), studio-recorder (live recording),
// studio-audio (audio -> pattern, loaded on demand).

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
  setLength,
  toDict,
  trackColor,
} from "./studio-model.js";
import { translator } from "./studio-strings.js";
import { DIALOG_STYLE, confirmDialog, openDialog, toast } from "./studio-dialogs.js";
import { RECORDER_STYLE, Recorder } from "./studio-recorder.js";

const GRID_MS = 50;
const LANE_HEIGHT = 120;
const LANE_PAD = 10;
const PREVIEW_LIMIT_MS = 30000;
const PREVIEW_DEBOUNCE_MS = 400;
const IMPORT_ACCEPT = ".funscript,.json,.csv,.txt";

const STYLE = `
:host { display: block; height: 100%; background: var(--primary-background-color); color: var(--primary-text-color); font-family: var(--paper-font-body1_-_font-family, inherit); font-size: 14px; position: relative; --radius: 16px; --radius-small: 12px; --soft-shadow: 0 1px 2px rgba(0, 0, 0, .05), 0 6px 20px rgba(0, 0, 0, .06); --ease: cubic-bezier(.2, .8, .2, 1); --accent-a: ${CATEGORY_COLORS.user}; --accent-b: #D4537E; }
* { box-sizing: border-box; }
.toolbar { position: relative; display: flex; align-items: center; gap: 8px; height: var(--header-height, 56px); padding: 0 12px; background: var(--app-header-background-color, var(--primary-color)); color: var(--app-header-text-color, white); }
.toolbar::after { content: ""; position: absolute; left: 0; right: 0; bottom: 0; height: 2px; background: linear-gradient(90deg, var(--accent-a), var(--accent-b)); opacity: .55; }
.toolbar .title { font-size: 20px; flex: 1; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.toolbar select, .toolbar button { color: inherit; background: transparent; border-color: rgba(255, 255, 255, .45); max-width: 45vw; }
.toolbar button:hover:not(:disabled) { background: rgba(255, 255, 255, .12); border-color: currentColor; }
.toolbar button.active { background: rgba(255, 255, 255, .22); }
.toolbar option { color: var(--primary-text-color); background: var(--card-background-color); }
.toolbar button.panic { background: #E24B4A; border-color: #E24B4A; color: white; font-weight: 500; box-shadow: 0 2px 10px rgba(226, 75, 74, .35); }
.toolbar button.panic:hover:not(:disabled) { background: #c93b3a; border-color: #c93b3a; }
.body { position: relative; height: calc(100% - var(--header-height, 56px)); overflow: hidden; }
main { height: 100%; overflow: auto; padding: 20px 16px; scroll-behavior: smooth; }
.content { max-width: 1280px; margin: 0 auto; }
.drawer { position: absolute; top: 0; left: 0; bottom: 0; z-index: 4; width: min(320px, 100%); overflow-y: auto; padding: 14px; background: var(--card-background-color); border-right: 1px solid var(--divider-color); border-radius: 0 var(--radius) var(--radius) 0; transform: translateX(-105%); visibility: hidden; transition: transform .28s var(--ease), visibility .28s; }
.drawer.open { transform: none; visibility: visible; box-shadow: 8px 0 32px rgba(0, 0, 0, .14); }
.drawer-backdrop { position: absolute; inset: 0; z-index: 3; background: rgba(0, 0, 0, .25); backdrop-filter: blur(2px); opacity: 0; pointer-events: none; transition: opacity .28s; }
.drawer-backdrop.open { opacity: 1; pointer-events: auto; }
.toolbar button.library-toggle { display: inline-flex; align-items: center; gap: 6px; }
.empty-actions { display: flex; gap: 8px; justify-content: center; flex-wrap: wrap; margin-top: 20px; }
.plan { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin: 8px 0 2px; font-size: 12px; color: var(--secondary-text-color); }
.plan:empty { display: none; }
.chip { display: inline-flex; align-items: center; gap: 6px; padding: 4px 12px; border-radius: 999px; background: var(--secondary-background-color); color: var(--primary-text-color); animation: pop .25s var(--ease); }
.chip.unused { color: var(--secondary-text-color); text-decoration: line-through; }
input, select, button { font: inherit; color: var(--primary-text-color); background: var(--card-background-color); border: 1px solid var(--divider-color); border-radius: var(--radius-small); height: 36px; padding: 0 12px; transition: border-color .15s, background-color .15s, box-shadow .15s, transform .1s; }
input:focus, select:focus, textarea:focus { outline: none; border-color: var(--primary-color); box-shadow: 0 0 0 3px color-mix(in srgb, var(--primary-color) 22%, transparent); }
input[type=range] { padding: 0; border: none; background: transparent; box-shadow: none; }
input[type=range], input[type=checkbox] { accent-color: var(--primary-color); }
button { cursor: pointer; white-space: nowrap; }
button:hover:not(:disabled) { border-color: var(--primary-color); background: color-mix(in srgb, var(--primary-color) 8%, var(--card-background-color)); }
button:active:not(:disabled) { transform: scale(.96); }
button.primary { background: var(--primary-color); color: var(--text-primary-color, white); border-color: var(--primary-color); box-shadow: 0 2px 8px color-mix(in srgb, var(--primary-color) 35%, transparent); }
button.primary:hover:not(:disabled) { background: color-mix(in srgb, var(--primary-color) 85%, black); }
button:disabled { opacity: .45; cursor: default; box-shadow: none; }
.segmented { display: inline-flex; padding: 3px; gap: 2px; border-radius: 999px; background: var(--secondary-background-color); }
.segmented button { border: none; border-radius: 999px; height: 30px; background: transparent; }
.segmented button.on { background: var(--card-background-color); color: var(--primary-color); box-shadow: 0 1px 4px rgba(0, 0, 0, .15); font-weight: 500; }
.search { width: 100%; margin-bottom: 10px; border-radius: 999px; padding: 0 16px; }
.side-actions { display: flex; gap: 6px; margin-bottom: 6px; }
.side-actions button { flex: 1; }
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
.lane-head { display: flex; align-items: center; gap: 8px; margin: 12px 0 6px; font-size: 13px; }
.lane-head .grow { color: var(--secondary-text-color); }
.lanes { overflow-x: auto; scrollbar-width: thin; }
svg.lane { display: block; touch-action: none; user-select: none; background: var(--secondary-background-color); border-radius: var(--radius-small); cursor: crosshair; transition: box-shadow .2s; }
svg.lane:hover { box-shadow: inset 0 0 0 1px var(--divider-color); }
svg.lane.draw { cursor: cell; }
svg.lane.readonly { cursor: default; }
.curve { fill: none; stroke-width: 3; stroke-linecap: round; stroke-linejoin: round; }
.stroke { fill: none; stroke-width: 3; stroke-dasharray: 6 4; stroke-linecap: round; }
.point { stroke: var(--card-background-color); stroke-width: 2.5; cursor: grab; transition: r .15s var(--ease); }
.point:hover { r: 8; }
.point.selected { r: 9; stroke: var(--primary-text-color); }
.midline { stroke: var(--divider-color); stroke-dasharray: 4 4; }
.grid { stroke: var(--divider-color); stroke-width: 1; opacity: .7; }
.label { fill: var(--secondary-text-color); font-size: 11px; }
.staircase { fill: none; stroke-width: 2; stroke-dasharray: 5 4; opacity: .8; }
.step-guide { stroke: var(--divider-color); stroke-width: 1; stroke-dasharray: 2 6; }
.steps-note { color: var(--secondary-text-color); }
.cursor { stroke: #E24B4A; stroke-width: 2; filter: drop-shadow(0 0 4px rgba(226, 75, 74, .8)); }
.cursor-dot { fill: #fff; stroke: #E24B4A; stroke-width: 3; filter: drop-shadow(0 0 6px rgba(226, 75, 74, .7)); }
.notice { padding: 12px 14px; border-radius: var(--radius-small); background: color-mix(in srgb, ${CATEGORY_COLORS.pack} 12%, var(--card-background-color)); color: var(--primary-text-color); margin-bottom: 14px; }
.hint { font-size: 12px; color: var(--secondary-text-color); margin-top: 4px; }
.empty { padding: 56px 16px; text-align: center; color: var(--secondary-text-color); line-height: 1.6; }
.empty svg { display: block; width: 180px; height: 90px; margin: 0 auto 18px; }
.empty .wave-bg { stroke: color-mix(in srgb, var(--accent-a) 25%, transparent); }
.empty .wave-flow { stroke: url(#empty-gradient); stroke-dasharray: 90 400; animation: flow 3.2s linear infinite; }
.small { height: 32px; padding: 0 10px; font-size: 13px; }
label.check { display: inline-flex; align-items: center; gap: 6px; cursor: pointer; }
label.check input { height: auto; }
.length input { width: 90px; }
.drop { position: absolute; inset: 12px; z-index: 5; display: none; align-items: center; justify-content: center; background: color-mix(in srgb, var(--accent-a) 14%, transparent); border: 3px dashed var(--accent-a); border-radius: var(--radius); font-size: 18px; pointer-events: none; backdrop-filter: blur(3px); }
:host(.dragging) .drop { display: flex; animation: pop .2s var(--ease); }
.dropzone { border: 2px dashed var(--divider-color); border-radius: var(--radius-small); padding: 22px; text-align: center; color: var(--secondary-text-color); cursor: pointer; transition: border-color .15s, background-color .15s; }
.dropzone:hover { border-color: var(--accent-a); background: color-mix(in srgb, var(--accent-a) 6%, transparent); }
.dropzone.has-file { border-color: var(--accent-a); border-style: solid; color: var(--primary-text-color); }
.slider-row { display: grid; grid-template-columns: 150px minmax(0, 1fr) 48px; align-items: center; gap: 8px; margin: 6px 0; font-size: 13px; }
.mini { width: 100%; height: 70px; background: var(--secondary-background-color); border-radius: var(--radius-small); display: block; }
@keyframes rise { from { opacity: 0; transform: translateY(6px); } }
@keyframes pop { from { opacity: 0; transform: scale(.94); } }
@keyframes flow { to { stroke-dashoffset: -490; } }
@media (max-width: 640px) { .toolbar .title { display: none; } .toolbar .panic .label { display: none; } .toolbar { gap: 6px; padding: 0 6px; } main { padding: 14px 10px; } }
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { animation: none !important; transition: none !important; } }
${DIALOG_STYLE}
${RECORDER_STYLE}
`;

class LovensePatternStudio extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._t = translator(() => this._hass);
    this._library = [];
    this._toys = [];
    this._toyId = null;
    this._search = "";
    this._selectedId = null;
    this._item = null; // library summary of the selected pattern
    this._draft = null;
    this._dirty = false;
    this._selected = null; // {track, frame}
    this._zoom = 1;
    this._mode = "points";
    this._preview = null;
    this._previewTimer = null;
    this._previewSync = null;
    this._raf = null;
    this._drag = null;
    this._recorder = null;
    this._onKey = (event) => this._handleKey(event);
    this._onResize = () => this._renderLanes();
  }

  // -- Home Assistant panel API ---------------------------------------------------

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (this._menuButton) this._menuButton.hass = hass;
    if (first) this._start();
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
  }

  set route(route) {
    this._route = route;
  }

  connectedCallback() {
    window.addEventListener("keydown", this._onKey);
    window.addEventListener("resize", this._onResize);
  }

  disconnectedCallback() {
    window.removeEventListener("keydown", this._onKey);
    window.removeEventListener("resize", this._onResize);
    if (this._preview) this._stopPreview();
    this._recorder?.close();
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

  // -- startup ---------------------------------------------------------------------

  async _start() {
    this._renderShell();
    await Promise.all([this._loadLibrary(), this._loadToys()]);
  }

  async _loadLibrary() {
    try {
      this._library = (await this._ws("patterns/list")).patterns;
    } catch (err) {
      this._fail(err);
    }
    this._renderLibrary();
  }

  async _loadToys() {
    try {
      this._toys = (await this._ws("toys")).toys;
    } catch (err) {
      this._fail(err);
      this._toys = [];
    }
    if (!this._toys.some((toy) => toy.device_id === this._toyId)) {
      const connected = this._toys.find((toy) => toy.connected) || this._toys[0];
      this._toyId = connected ? connected.device_id : null;
    }
    this._renderToolbar();
    this._renderLanes(); // the toy's steps, volume or start level may have changed
  }

  // -- shell -----------------------------------------------------------------------

  _renderShell() {
    const t = this._t;
    this.shadowRoot.innerHTML = `
      <style>${STYLE}</style>
      <div class="toolbar">
        <span class="menu"></span>
        <button class="small library-toggle" aria-expanded="false">☰ <span>${escapeHtml(t("library"))}</span></button>
        <span class="title">Pattern Studio</span>
        <select class="toys small" aria-label="toy"></select>
        <button class="preview small"></button>
        <button class="panic small" title="${escapeHtml(t("stop_all_hint"))}">■<span class="label"> ${escapeHtml(t("stop_all"))}</span></button>
      </div>
      <div class="body">
        <main><div class="content"><div class="recorder-slot"></div><div class="editor"></div></div></main>
        <div class="drawer-backdrop"></div>
        <aside class="drawer">
          <input class="search" type="search" placeholder="${escapeHtml(t("search"))}">
          <div class="side-actions">
            <button class="small new">+ ${escapeHtml(t("new"))}</button>
            <button class="small import">${escapeHtml(t("import"))}</button>
          </div>
          <div class="side-actions">
            <button class="small record-open">● ${escapeHtml(t("record"))}</button>
            <button class="small audio">${escapeHtml(t("audio"))}</button>
          </div>
          <div class="list"></div>
        </aside>
      </div>
      <div class="drop">${escapeHtml(t("import_drop"))}</div>`;
    const menu = document.createElement("ha-menu-button");
    menu.hass = this._hass;
    menu.narrow = this._narrow;
    this._menuButton = menu;
    this.shadowRoot.querySelector(".menu").append(menu);

    const root = this.shadowRoot;
    const search = root.querySelector(".search");
    search.addEventListener("input", () => {
      this._search = search.value.trim().toLowerCase();
      this._renderLibrary();
    });
    root.querySelector(".list").addEventListener("click", (event) => {
      const target = event.target.closest("[data-id]");
      if (target) this._select(target.dataset.id);
    });
    root.querySelector(".panic").addEventListener("click", () => this._stopAll());
    root.querySelector(".library-toggle").addEventListener("click", () => this._setDrawer(!this._drawerOpen));
    root.querySelector(".drawer-backdrop").addEventListener("click", () => this._setDrawer(false));
    this._bindActions(root.querySelector(".drawer"));
    const toys = root.querySelector(".toys");
    toys.addEventListener("focus", () => this._loadToys());
    toys.addEventListener("change", () => {
      if (this._preview) this._stopPreview();
      this._toyId = toys.value;
      this._updatePlan();
      this._renderLanes();
    });
    root
      .querySelector(".preview")
      .addEventListener("click", () => (this._preview ? this._stopPreview() : this._startPreview()));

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
      if (file) this._importDialog(file);
    });

    this._renderToolbar();
    this._renderLibrary();
    this._renderEditor();
    this._setDrawer(true);
  }

  /** New / Import / Record / From audio buttons inside `container`. */
  _bindActions(container) {
    const actions = {
      ".new": () => this._newPattern(),
      ".import": () => this._importDialog(),
      ".audio": () => this._audioDialog(),
      ".record-open": () => this._openRecorder(),
    };
    for (const [selector, action] of Object.entries(actions)) {
      container.querySelector(selector)?.addEventListener("click", () => {
        this._setDrawer(false);
        action();
      });
    }
  }

  _setDrawer(open) {
    this._drawerOpen = open;
    const root = this.shadowRoot;
    root.querySelector(".drawer")?.classList.toggle("open", open);
    root.querySelector(".drawer-backdrop")?.classList.toggle("open", open);
    root.querySelector(".library-toggle")?.setAttribute("aria-expanded", String(open));
    if (open) {
      root.querySelector(`.item[data-id="${CSS.escape(this._selectedId || "")}"]`)?.scrollIntoView({ block: "nearest" });
    }
  }

  _renderToolbar() {
    const select = this.shadowRoot.querySelector(".toys");
    const button = this.shadowRoot.querySelector(".preview");
    if (!select) return;
    if (!this._toys.length) {
      select.innerHTML = `<option>${escapeHtml(this._t("no_toys"))}</option>`;
      select.disabled = true;
    } else {
      select.disabled = false;
      select.innerHTML = this._toys
        .map(
          (toy) =>
            `<option value="${escapeHtml(toy.device_id)}" ${toy.device_id === this._toyId ? "selected" : ""}>` +
            `${escapeHtml(toy.name)}${toy.connected ? "" : ` (${escapeHtml(this._t("offline"))})`}</option>`
        )
        .join("");
    }
    button.textContent = this._preview ? `■ ${this._t("stop")}` : `▶ ${this._t("preview")}`;
    button.classList.toggle("active", !!this._preview);
    button.disabled = !this._draft || !this._toyId;
  }

  _renderLibrary() {
    const list = this.shadowRoot.querySelector(".list");
    if (!list) return;
    const groups = { user: [], generated: [], pack: [] };
    for (const item of this._library) {
      if (this._search && !item.name.toLowerCase().includes(this._search)) continue;
      (groups[item.category] || (groups[item.category] = [])).push(item);
    }
    let html = "";
    for (const [category, items] of Object.entries(groups)) {
      if (!items.length) continue;
      const color = CATEGORY_COLORS[category] || CATEGORY_COLORS.pack;
      html += `<div class="group"><span class="dot" style="background:${color}"></span>${escapeHtml(this._t(`category_${category}`))} · ${items.length}</div>`;
      html += items
        .map((item) => {
          const selected = item.id === this._selectedId;
          return `<div class="item ${selected ? "selected" : ""}" data-id="${escapeHtml(item.id)}" title="${escapeHtml(item.name)}" style="--item-color:${color}"><span>${escapeHtml(item.name)}</span></div>`;
        })
        .join("");
    }
    list.innerHTML = html;
  }

  // -- editor ----------------------------------------------------------------------

  _renderEditor() {
    const t = this._t;
    const editor = this.shadowRoot.querySelector(".editor");
    if (!this._draft) {
      const wave = "M8 52 C 30 52, 34 14, 58 14 S 88 80, 112 80 S 150 30, 172 40";
      editor.innerHTML = `<div class="empty">
        <svg viewBox="0 0 180 90" aria-hidden="true">
          <defs><linearGradient id="empty-gradient" x1="0" x2="1"><stop offset="0" stop-color="${CATEGORY_COLORS.user}"/><stop offset="1" stop-color="#D4537E"/></linearGradient></defs>
          <path class="wave-bg" d="${wave}" fill="none" stroke-width="6" stroke-linecap="round"/>
          <path class="wave-flow" d="${wave}" fill="none" stroke-width="6" stroke-linecap="round"/>
        </svg>
        ${escapeHtml(t("empty"))}
        <div class="empty-actions">
          <button class="open-library primary">☰ ${escapeHtml(t("library"))}</button>
          <button class="new">+ ${escapeHtml(t("new"))}</button>
          <button class="record-open">● ${escapeHtml(t("record"))}</button>
          <button class="import">${escapeHtml(t("import"))}</button>
          <button class="audio">${escapeHtml(t("audio"))}</button>
        </div></div>`;
      editor.querySelector(".open-library").addEventListener("click", () => this._setDrawer(true));
      this._bindActions(editor);
      this._renderToolbar();
      return;
    }
    const editable = this._editable;
    const missing = TRACK_TYPES.filter((kind) => !(kind in this._draft.tracks));
    const lengthS = round(duration(this._draft) / 1000, 2);
    editor.innerHTML = `
      ${editable ? "" : `<div class="notice">${escapeHtml(t("read_only"))}</div>`}
      <div class="row">
        <input class="name grow" aria-label="${escapeHtml(t("name"))}" placeholder="${escapeHtml(t("name"))}" value="${escapeHtml(this._draft.name)}" ${editable ? "" : "disabled"}>
        <label class="check"><input type="checkbox" class="loop" ${this._draft.loop ? "checked" : ""} ${editable ? "" : "disabled"}>${escapeHtml(t("loop"))}</label>
        ${editable ? `<button class="save primary" ${this._dirty ? "" : "disabled"}>${escapeHtml(t("save"))}</button>` : ""}
        <button class="duplicate">${escapeHtml(t("duplicate"))}</button>
        <button class="share">${escapeHtml(t("share"))}</button>
        ${editable && this._item ? `<button class="delete">${escapeHtml(t("delete"))}</button>` : ""}
      </div>
      <div class="card">
        <div class="row" style="margin-bottom:4px">
          ${
            editable
              ? `<span class="segmented">
                  <button class="small mode ${this._mode === "points" ? "on" : ""}" data-mode="points">${escapeHtml(t("mode_points"))}</button>
                  <button class="small mode ${this._mode === "draw" ? "on" : ""}" data-mode="draw">${escapeHtml(t("mode_draw"))}</button>
                </span>`
              : ""
          }
          <label class="length check" title="${escapeHtml(t("length_hint"))}">${escapeHtml(t("length"))}
            <input class="small length-input" type="number" min="0.1" max="${MAX_DURATION_MS / 1000}" step="0.1" value="${lengthS}" ${editable ? "" : "disabled"}>
          </label>
          ${editable ? `<label class="check" title="${escapeHtml(t("length_hint"))}"><input type="checkbox" class="stretch">${escapeHtml(t("stretch"))}</label>` : ""}
          <span class="grow"></span>
          <button class="small zoom-out" aria-label="${escapeHtml(t("zoom_out"))}">−</button>
          <button class="small zoom-in" aria-label="${escapeHtml(t("zoom_in"))}">+</button>
          ${
            editable && missing.length
              ? `<select class="small add-track"><option value="">${escapeHtml(t("add_track"))}</option>${missing
                  .map((kind) => `<option value="${kind}">${escapeHtml(t(`track_${kind}`))}</option>`)
                  .join("")}</select>`
              : ""
          }
        </div>
        <div class="hint">${escapeHtml(editable ? t(this._mode === "draw" ? "hint_draw" : "hint_points") : "")}</div>
        <div class="plan"></div>
        <div class="lanes"></div>
      </div>
      <div class="card props"></div>`;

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
    on(".duplicate", "click", () => this._duplicate());
    on(".share", "click", () => this._shareDialog());
    on(".delete", "click", () => this._delete());
    on(".zoom-in", "click", () => this._setZoom(this._zoom * 1.5));
    on(".zoom-out", "click", () => this._setZoom(this._zoom / 1.5));
    on(".length-input", "change", (event) => {
      const seconds = Number(event.target.value);
      if (!(seconds > 0)) return;
      const stretch = editor.querySelector(".stretch")?.checked;
      setLength(this._draft, seconds * 1000, stretch);
      this._selected = null;
      this._changed();
      this._renderLanes();
      this._renderProps();
    });
    editor.querySelectorAll(".mode").forEach((button) =>
      button.addEventListener("click", () => {
        this._mode = button.dataset.mode;
        this._selected = null;
        this._renderEditor();
      })
    );
    on(".add-track", "change", (event) => {
      const kind = event.target.value;
      if (!kind) return;
      const end = duration(this._draft);
      const level = isSigned(kind) ? 0 : 0.5;
      this._draft.tracks[kind] = [
        { t: 0, v: level, i: "linear" },
        { t: end, v: level, i: "linear" },
      ];
      this._changed();
      this._renderEditor();
    });
    this._renderLanes();
    this._renderProps();
    this._renderToolbar();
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

  _trackLabel(track) {
    const index = track.includes(":") ? ` ${Number(track.split(":")[1]) + 1}` : "";
    return `${this._t(`track_${kindOf(track)}`)}${index}`;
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
    target.innerHTML = chips.length ? `<span>${escapeHtml(t("plan_on", { toy: toy.name }))}</span>${chips.join("")}` : "";
  }

  _laneWidth() {
    // the whole pattern fits at zoom 1; zooming widens the lanes (scrolls)
    const lanes = this.shadowRoot.querySelector(".lanes");
    const visible = Math.max(280, (lanes?.clientWidth || 600) - 2);
    return Math.round(visible * this._zoom);
  }

  _renderLanes() {
    const container = this.shadowRoot.querySelector(".lanes");
    if (!container || !this._draft) return;
    const width = this._laneWidth();
    const viewMs = Math.max(5000, duration(this._draft) * 1.1);
    this._geometry = { width, viewMs };
    const editable = this._editable;
    const tracks = Object.keys(this._draft.tracks).sort(
      (a, b) => TRACK_TYPES.indexOf(kindOf(a)) - TRACK_TYPES.indexOf(kindOf(b)) || a.localeCompare(b)
    );
    container.innerHTML = tracks
      .map((track) => {
        const removable = editable && tracks.length > 1;
        return `
        <div class="lane-head">
          <span class="dot" style="background:${trackColor(track)}"></span>
          <strong>${escapeHtml(this._trackLabel(track))}</strong>
          <span class="grow">${this._draft.tracks[track].length}${
            this._steps(track) ? ` · <span class="steps-note">${escapeHtml(this._t("steps_note", { toy: this._toy().name, steps: this._steps(track).levels }))}</span>` : ""
          }</span>
          ${removable ? `<button class="small remove-track" data-track="${escapeHtml(track)}">${escapeHtml(this._t("remove_track"))}</button>` : ""}
        </div>
        <svg class="lane ${editable ? this._mode : "readonly"}" data-track="${escapeHtml(track)}" width="${width}" height="${LANE_HEIGHT}" viewBox="0 0 ${width} ${LANE_HEIGHT}">
          ${this._laneSvg(track, width, viewMs)}
        </svg>`;
      })
      .join("");
    container.querySelectorAll(".remove-track").forEach((button) =>
      button.addEventListener("click", () => {
        delete this._draft.tracks[button.dataset.track];
        if (this._selected?.track === button.dataset.track) this._selected = null;
        this._changed();
        this._renderEditor();
      })
    );
    container.querySelectorAll("svg.lane").forEach((svg) => this._bindLane(svg));
    const input = this.shadowRoot.querySelector(".length-input");
    if (input && this.shadowRoot.activeElement !== input) input.value = round(duration(this._draft) / 1000, 2);
    this._drawCursor();
  }

  _y(track, value) {
    const norm = isSigned(track) ? (value + 1) / 2 : value;
    return LANE_PAD + (1 - norm) * (LANE_HEIGHT - 2 * LANE_PAD);
  }

  _laneSvg(track, width, viewMs, stroke = null) {
    const frames = this._draft.tracks[track];
    const color = trackColor(track);
    const x = (time) => (time / viewMs) * width;
    const seconds = this._t("seconds");
    let grid = "";
    const step = viewMs > 600000 ? 60000 : viewMs > 120000 ? 10000 : viewMs > 20000 ? 5000 : 1000;
    for (let time = 0; time <= viewMs; time += step) {
      grid += `<line class="grid" x1="${x(time)}" y1="0" x2="${x(time)}" y2="${LANE_HEIGHT}"/>`;
      const label = time >= 60000 ? `${Math.floor(time / 60000)}:${String((time % 60000) / 1000).padStart(2, "0")}` : `${time / 1000} ${seconds}`;
      grid += `<text class="label" x="${x(time) + 3}" y="${LANE_HEIGHT - 3}">${label}</text>`;
    }
    const zero = this._y(track, 0);
    const mid = isSigned(track) ? `<line class="midline" x1="0" y1="${zero}" x2="${width}" y2="${zero}"/>` : "";
    const end = frames.length ? frames[frames.length - 1].t : 0;
    let path = "";
    const last = Math.min(width, x(end));
    for (let px = 0; px <= last; px += 2) {
      path += `${px ? "L" : "M"}${px.toFixed(1)} ${this._y(track, sample(frames, (px / width) * viewMs)).toFixed(1)} `;
    }
    const gradient = `fill-${track.replace(/[^a-z0-9]/gi, "-")}`;
    const defs = `<defs><linearGradient id="${gradient}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${color}" stop-opacity=".42"/><stop offset="1" stop-color="${color}" stop-opacity=".03"/></linearGradient></defs>`;
    const area = path ? `<path class="area" fill="url(#${gradient})" d="${path} L${last.toFixed(1)} ${zero} L0 ${zero} Z"/>` : "";
    // with many keyframes (recordings) only the selected point is drawn as a handle
    const many = frames.length > 400 && this._zoom < 8;
    const points = frames
      .map((frame, index) => {
        const selected = this._selected?.frame === frame;
        if (many && !selected) return "";
        return `<circle class="point ${selected ? "selected" : ""}" fill="${color}" data-index="${index}" cx="${x(frame.t)}" cy="${this._y(track, frame.v)}" r="6"/>`;
      })
      .join("");
    // coarse outputs (the Max's air pump has 3 steps): show what the toy gets
    const steps = this._steps(track);
    let staircase = "";
    if (steps) {
      let d = "";
      for (let level = 1; level < steps.levels; level++) {
        const y = this._y(track, level / steps.levels).toFixed(1);
        staircase += `<line class="step-guide" x1="0" y1="${y}" x2="${width}" y2="${y}"/>`;
      }
      let previous = null;
      for (let px = 0; px <= last; px += 2) {
        const out = steps.quantize(sample(frames, (px / width) * viewMs));
        const y = this._y(track, out / steps.levels).toFixed(1);
        d += previous === null ? `M${px} ${y}` : previous !== y ? ` L${px} ${previous} L${px} ${y}` : "";
        previous = y;
      }
      if (previous !== null) d += ` L${last.toFixed(1)} ${previous}`;
      staircase += `<path class="staircase" stroke="${color}" d="${d}"/>`;
    }
    const strokePath = stroke?.length
      ? `<path class="stroke" stroke="${color}" d="${stroke.map((p, i) => `${i ? "L" : "M"}${x(p.t).toFixed(1)} ${this._y(track, p.v).toFixed(1)}`).join(" ")}"/>`
      : "";
    return `${defs}${grid}${mid}${area}${staircase}<path class="curve" stroke="${color}" d="${path}"/>${points}${strokePath}<line class="cursor" x1="-10" y1="0" x2="-10" y2="${LANE_HEIGHT}"/><circle class="cursor-dot" cx="-20" cy="-20" r="5"/>`;
  }

  _renderProps() {
    const props = this.shadowRoot.querySelector(".props");
    if (!props) return;
    const selected = this._selected;
    if (!selected || !this._editable) {
      props.style.display = "none";
      return;
    }
    props.style.display = "";
    const t = this._t;
    const { track, frame } = selected;
    const low = isSigned(track) ? -100 : 0;
    props.style.borderLeft = `3px solid ${trackColor(track)}`;
    props.innerHTML = `
      <div class="row" style="margin:0">
        <strong>${escapeHtml(t("point"))} · ${escapeHtml(t(`track_${kindOf(track)}`))}</strong>
        <label>${escapeHtml(t("time"))} <input class="p-time" type="number" min="0" step="0.05" style="width:100px" value="${(frame.t / 1000).toFixed(2)}"></label>
        <label>${escapeHtml(t("value"))} <input class="p-value" type="number" min="${low}" max="100" step="1" style="width:80px" value="${Math.round(frame.v * 100)}"></label>
        <select class="p-interp">${INTERPOLATIONS.map(
          (interp) => `<option value="${interp}" ${frame.i === interp ? "selected" : ""}>${escapeHtml(t(`interp_${interp}`))}</option>`
        ).join("")}</select>
        <button class="p-delete">${escapeHtml(t("delete"))}</button>
      </div>`;
    props.querySelector(".p-time").addEventListener("change", (event) => {
      frame.t = clamp(Math.round((Number(event.target.value) * 1000) / GRID_MS) * GRID_MS, 0, MAX_DURATION_MS);
      this._sortTrack(track);
      this._changed();
      this._renderLanes();
    });
    props.querySelector(".p-value").addEventListener("change", (event) => {
      frame.v = clamp(Number(event.target.value) / 100, low / 100, 1);
      this._changed();
      this._redrawLane(track);
    });
    props.querySelector(".p-interp").addEventListener("change", (event) => {
      frame.i = event.target.value;
      this._changed();
      this._redrawLane(track);
    });
    props.querySelector(".p-delete").addEventListener("click", () => this._deleteSelected());
  }

  // -- lane interaction --------------------------------------------------------------

  _pointerToValue(svg, track, event) {
    const rect = svg.getBoundingClientRect();
    const { width, viewMs } = this._geometry;
    const px = ((event.clientX - rect.left) / rect.width) * width;
    const py = ((event.clientY - rect.top) / rect.height) * LANE_HEIGHT;
    const time = clamp(Math.round(((px / width) * viewMs) / GRID_MS) * GRID_MS, 0, MAX_DURATION_MS);
    const norm = clamp(1 - (py - LANE_PAD) / (LANE_HEIGHT - 2 * LANE_PAD), 0, 1);
    const value = isSigned(track) ? norm * 2 - 1 : norm;
    return { time, value: Math.round(value * 100) / 100 };
  }

  _bindLane(svg) {
    const track = svg.dataset.track;
    if (!this._editable) return;
    svg.addEventListener("pointerdown", (event) => {
      if (event.button !== 0) return;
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
      this._redrawLane(track);
    });
    svg.addEventListener("pointermove", (event) => {
      const drag = this._drag;
      if (!drag || drag.pointerId !== event.pointerId) return;
      const { time, value } = this._pointerToValue(svg, track, event);
      if (drag.stroke) {
        const lastPoint = drag.stroke[drag.stroke.length - 1];
        if (lastPoint.t === time && lastPoint.v === value) return;
        drag.stroke.push({ t: time, v: value });
        svg.innerHTML = this._laneSvg(track, this._geometry.width, this._geometry.viewMs, drag.stroke);
        return;
      }
      if (time === drag.frame.t && value === drag.frame.v) return;
      drag.frame.t = time;
      drag.frame.v = value;
      drag.moved = true;
      this._sortTrack(track);
      this._redrawLane(track);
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
          this._draft.tracks[track] = applyStroke(this._draft.tracks[track], stroke);
          this._changed();
        }
        this._renderLanes();
        return;
      }
      this._renderLanes();
      this._renderProps();
      if (drag.moved) this._changed();
    };
    svg.addEventListener("pointerup", end);
    svg.addEventListener("pointercancel", end);
    svg.addEventListener("dblclick", (event) => {
      if (this._mode !== "points") return;
      const circle = event.target.closest("circle.point");
      if (!circle) return;
      this._selected = { track, frame: this._draft.tracks[track][Number(circle.dataset.index)] };
      this._deleteSelected();
    });
  }

  _redrawLane(track) {
    const svg = [...this.shadowRoot.querySelectorAll("svg.lane")].find((lane) => lane.dataset.track === track);
    if (!svg) return;
    svg.innerHTML = this._laneSvg(track, this._geometry.width, this._geometry.viewMs);
    const input = this.shadowRoot.querySelector(".length-input");
    if (input) input.value = round(duration(this._draft) / 1000, 2);
    this._drawCursor();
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
    this._renderLanes();
    this._renderProps();
  }

  _handleKey(event) {
    if (!this.isConnected) return;
    if (event.key === "Escape" && this._drawerOpen && !this.shadowRoot.querySelector(".dialog-backdrop")) {
      this._setDrawer(false);
      return;
    }
    if (!this._selected || !this._editable) return;
    if (this.shadowRoot.querySelector(".dialog-backdrop")) return;
    const path = event.composedPath();
    if (path.some((node) => node instanceof HTMLInputElement || node instanceof HTMLSelectElement || node instanceof HTMLTextAreaElement)) return;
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
      this._renderLanes();
      this._renderProps();
    }
  }

  _setZoom(zoom) {
    this._zoom = clamp(zoom, 1, 200);
    this._renderLanes();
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
    this._zoom = 1;
    this._renderLibrary();
    this._renderEditor();
    this._syncPreview();
  }

  async _select(id) {
    if (id === this._selectedId || !(await this._confirmDiscard())) return;
    try {
      const result = await this._ws("patterns/get", { pattern_id: id });
      const item = this._library.find((entry) => entry.id === id) || result;
      this._openDraft(fromDict(result.pattern), { item, id });
      this._setDrawer(false);
    } catch (err) {
      this._fail(err);
    }
  }

  async _newPattern() {
    if (!(await this._confirmDiscard())) return;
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
    } catch (err) {
      this._fail(err);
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
    this._recorder = new Recorder(slot, {
      t: this._t,
      ws: (type, data) => this._ws(type, data),
      deviceId: () => (this._toy()?.connected ? this._toyId : null),
      secondKind: () => (this._toy()?.tracks || []).find((kind) => kind !== "vibrate") || null,
      onError: (err) => this._fail(err),
      onClose: () => {
        this._recorder = null;
      },
      onDone: (result) => this._recorded(result),
    });
  }

  async _recorded(result) {
    if (!result) {
      this._toast(this._t("record_empty"));
      return;
    }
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

  async _importDialog(file = null) {
    const t = this._t;
    let chosen = file;
    const content = `
      <input type="file" class="file-input" accept="${IMPORT_ACCEPT}" hidden>
      <div class="dropzone ${chosen ? "has-file" : ""}">${escapeHtml(chosen ? chosen.name : t("import_drop"))}</div>
      ${
        this._isAdmin
          ? `<label class="field">${escapeHtml(t("import_url"))}</label><input class="url" type="url" placeholder="https://…">`
          : ""
      }
      <label class="field">${escapeHtml(t("name"))}</label><input class="import-name">
      <label class="field">${escapeHtml(t("import_mode"))}</label>
      <select class="import-mode"><option value="speed">${escapeHtml(t("mode_speed"))}</option><option value="position">${escapeHtml(t("mode_position"))}</option></select>`;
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
        zone.addEventListener("click", () => input.click());
        zone.addEventListener("dragover", (event) => event.preventDefault());
        zone.addEventListener("drop", (event) => {
          event.preventDefault();
          event.stopPropagation();
          if (event.dataTransfer?.files?.[0]) input.dispatchEvent(new CustomEvent("picked", { detail: event.dataTransfer.files[0] }));
        });
        const pick = (picked) => {
          chosen = picked;
          zone.textContent = picked.name;
          zone.classList.add("has-file");
        };
        input.addEventListener("change", () => input.files[0] && pick(input.files[0]));
        input.addEventListener("picked", (event) => pick(event.detail));
      },
      validate: async (dialog) => {
        const url = dialog.querySelector(".url")?.value.trim();
        const name = dialog.querySelector(".import-name").value.trim() || undefined;
        const mode = dialog.querySelector(".import-mode").value;
        try {
          if (chosen) {
            imported = await this._ws("patterns/import", {
              content: await chosen.text(),
              filename: chosen.name,
              name,
              funscript_mode: mode,
            });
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

  async _audioDialog() {
    const t = this._t;
    const audio = await import("./studio-audio.js");
    let decoded = null;
    let fileName = "";
    const sliders = [
      ["gain", t("audio_gain"), 50, 300, 100, "%"],
      ["floor", t("audio_floor"), 0, 60, 10, "%"],
      ["smooth", t("audio_smooth"), 0, 95, 50, "%"],
    ];
    const content = `
      <p class="hint" style="margin-top:0">${escapeHtml(t("audio_hint"))}</p>
      <input type="file" class="audio-input" accept="audio/*" hidden>
      <div class="dropzone">${escapeHtml(t("audio_file"))}</div>
      <label class="field">${escapeHtml(t("audio_track"))}</label>
      <select class="audio-track">${TRACK_TYPES.filter((kind) => !isSigned(kind))
        .map((kind) => `<option value="${kind}">${escapeHtml(t(`track_${kind}`))}</option>`)
        .join("")}</select>
      ${sliders
        .map(
          ([key, label, min, max, value, unit]) =>
            `<div class="slider-row"><span>${escapeHtml(label)}</span><input type="range" class="audio-${key}" min="${min}" max="${max}" step="5" value="${value}"><span class="audio-${key}-out">${value}${unit}</span></div>`
        )
        .join("")}
      <svg class="mini" viewBox="0 0 600 70" preserveAspectRatio="none"></svg>`;
    let frames = null;
    const { action, element } = await openDialog(this.shadowRoot, {
      title: t("audio_title"),
      content,
      actions: [
        { id: "cancel", label: t("cancel") },
        { id: "create", label: t("audio_create"), kind: "primary" },
      ],
      onOpen: (dialog) => {
        const input = dialog.querySelector(".audio-input");
        const zone = dialog.querySelector(".dropzone");
        const mini = dialog.querySelector(".mini");
        const options = () => ({
          gain: Number(dialog.querySelector(".audio-gain").value) / 100,
          floor: Number(dialog.querySelector(".audio-floor").value) / 100,
          smooth: Number(dialog.querySelector(".audio-smooth").value) / 100,
        });
        const redraw = () => {
          for (const [key, , , , , unit] of sliders) {
            dialog.querySelector(`.audio-${key}-out`).textContent = `${dialog.querySelector(`.audio-${key}`).value}${unit}`;
          }
          if (!decoded) return;
          frames = audio.envelopeToFrames(decoded.envelope, options());
          const end = frames[frames.length - 1]?.t || 1;
          const color = trackColor(dialog.querySelector(".audio-track").value);
          const path = frames.map((f, i) => `${i ? "L" : "M"}${((f.t / end) * 600).toFixed(1)} ${(66 - f.v * 62).toFixed(1)}`).join(" ");
          mini.innerHTML = `<path d="${path} L600 66 L0 66 Z" fill="${color}" opacity=".25"/><path d="${path}" fill="none" stroke="${color}" stroke-width="1.5"/>`;
        };
        const load = async (file) => {
          fileName = file.name.replace(/\.[^.]+$/, "");
          zone.textContent = t("audio_decoding");
          try {
            decoded = await audio.decodeEnvelope(file);
            zone.textContent = `${file.name} · ${Math.round(decoded.durationMs / 1000)} ${t("seconds")}`;
            zone.classList.add("has-file");
            redraw();
          } catch (err) {
            console.error(err);
            decoded = null;
            zone.textContent = t("audio_failed");
          }
        };
        zone.addEventListener("click", () => input.click());
        zone.addEventListener("dragover", (event) => event.preventDefault());
        zone.addEventListener("drop", (event) => {
          event.preventDefault();
          event.stopPropagation();
          if (event.dataTransfer?.files?.[0]) load(event.dataTransfer.files[0]);
        });
        input.addEventListener("change", () => input.files[0] && load(input.files[0]));
        dialog.addEventListener("input", redraw);
      },
      validate: () => (frames && frames.length > 1 ? "" : t("audio_failed")),
    });
    if (action !== "create" || !frames) return;
    if (!(await this._confirmDiscard())) return;
    const track = element.querySelector(".audio-track").value;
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
    this._renderToolbar();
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
    this._renderToolbar();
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
    const x = position == null || !geometry ? -10 : (position / geometry.viewMs) * geometry.width;
    this.shadowRoot.querySelectorAll("svg.lane").forEach((svg) => {
      const line = svg.querySelector("line.cursor");
      line?.setAttribute("x1", x);
      line?.setAttribute("x2", x);
      // a glowing dot rides on each curve at the playing position
      const dot = svg.querySelector("circle.cursor-dot");
      const frames = this._draft?.tracks[svg.dataset.track];
      if (!dot) return;
      if (position == null || !frames) {
        dot.setAttribute("cx", -20);
        return;
      }
      dot.setAttribute("cx", x);
      dot.setAttribute("cy", this._y(svg.dataset.track, sample(frames, position)));
    });
  }
}

if (!customElements.get("lovense-pattern-studio")) {
  customElements.define("lovense-pattern-studio", LovensePatternStudio);
}
