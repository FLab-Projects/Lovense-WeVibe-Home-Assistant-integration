// Pattern Studio for the Lovense & WeVibe integration.
//
// A plain web component (no build step, no dependencies). Home Assistant
// passes `hass`, `narrow`, `route` and `panel`; everything else goes through
// the integration's WebSocket commands (lovense_wevibe/patterns/*).

const DOMAIN = "lovense_wevibe";
const TRACK_TYPES = ["vibrate", "rotate", "constrict", "oscillate"];
const SIGNED = new Set(["rotate"]);
const INTERPOLATIONS = ["linear", "ease", "step"];
const GRID_MS = 50;
const LANE_HEIGHT = 120;
const LANE_PAD = 10;
const PREVIEW_LIMIT_MS = 30000;
const PREVIEW_DEBOUNCE_MS = 400;

const STRINGS = {
  en: {
    search: "Search",
    category_user: "My patterns",
    category_generated: "Generated",
    category_pack: "Pattern pack",
    new: "New",
    save: "Save",
    duplicate: "Duplicate",
    delete: "Delete",
    preview: "Preview",
    stop: "Stop",
    no_toys: "No toys",
    offline: "offline",
    name: "Name",
    loop: "Loop",
    add_track: "Add track",
    remove_track: "Remove track",
    point: "Point",
    time: "Time, s",
    value: "Value, %",
    interp_linear: "Line",
    interp_ease: "Smooth",
    interp_step: "Step",
    track_vibrate: "Vibration",
    track_rotate: "Rotation",
    track_constrict: "Air",
    track_oscillate: "Oscillation",
    zoom_in: "Zoom in",
    zoom_out: "Zoom out",
    read_only: "Built-in patterns are read-only. Duplicate it to edit your own copy.",
    hint: "Click a lane to add a point, drag to move it, double-click to delete it.",
    empty: "Pick a pattern on the left or create a new one.",
    discard: "Discard the unsaved changes?",
    confirm_delete: "Delete this pattern?",
    saved: "Saved",
    deleted: "Deleted",
    new_name: "New pattern",
    copy_suffix: "copy",
    preview_stopped: "Preview stopped after 30 seconds without changes",
    length: "Length",
    seconds: "s",
    library: "Library",
    error: "Something went wrong",
  },
  ru: {
    search: "Поиск",
    category_user: "Мои паттерны",
    category_generated: "Генерируемые",
    category_pack: "Набор паттернов",
    new: "Новый",
    save: "Сохранить",
    duplicate: "Дублировать",
    delete: "Удалить",
    preview: "Проверить",
    stop: "Стоп",
    no_toys: "Нет игрушек",
    offline: "не в сети",
    name: "Название",
    loop: "Повтор",
    add_track: "Добавить дорожку",
    remove_track: "Убрать дорожку",
    point: "Точка",
    time: "Время, с",
    value: "Значение, %",
    interp_linear: "Линия",
    interp_ease: "Плавно",
    interp_step: "Ступень",
    track_vibrate: "Вибрация",
    track_rotate: "Вращение",
    track_constrict: "Воздух",
    track_oscillate: "Осцилляция",
    zoom_in: "Приблизить",
    zoom_out: "Отдалить",
    read_only: "Встроенные паттерны только для чтения. Сделайте копию, чтобы править её.",
    hint: "Клик по дорожке добавляет точку, перетаскивание двигает, двойной клик удаляет.",
    empty: "Выберите паттерн слева или создайте новый.",
    discard: "Отменить несохранённые изменения?",
    confirm_delete: "Удалить этот паттерн?",
    saved: "Сохранено",
    deleted: "Удалено",
    new_name: "Новый паттерн",
    copy_suffix: "копия",
    preview_stopped: "Проверка остановлена: 30 секунд без изменений",
    length: "Длина",
    seconds: "с",
    library: "Библиотека",
    error: "Что-то пошло не так",
  },
};

// -- pattern helpers (mirror pattern_model.py) -------------------------------------

function kindOf(track) {
  return track.split(":")[0];
}

function signed(track) {
  return SIGNED.has(kindOf(track));
}

export function sample(frames, time) {
  if (!frames.length) return 0;
  if (time <= frames[0].t) return frames[0].v;
  for (let index = 1; index < frames.length; index++) {
    const after = frames[index];
    if (time < after.t) {
      const before = frames[index - 1];
      if (after.i === "step") return before.v;
      const span = after.t - before.t;
      let fraction = span ? (time - before.t) / span : 1;
      if (after.i === "ease") fraction = (1 - Math.cos(Math.PI * fraction)) / 2;
      return before.v + (after.v - before.v) * fraction;
    }
  }
  return frames[frames.length - 1].v;
}

function duration(draft) {
  let end = 100;
  for (const frames of Object.values(draft.tracks)) {
    if (frames.length) end = Math.max(end, frames[frames.length - 1].t);
  }
  return end;
}

function fromDict(data) {
  const tracks = {};
  for (const [track, frames] of Object.entries(data.tracks || {})) {
    tracks[track] = frames.map((frame) => ({ t: frame[0], v: frame[1], i: frame[2] || "linear" }));
  }
  return {
    name: data.name || "",
    loop: data.loop !== false,
    author: data.author,
    tags: data.tags || [],
    tracks,
  };
}

function toDict(draft) {
  const tracks = {};
  for (const [track, frames] of Object.entries(draft.tracks)) {
    tracks[track] = [...frames]
      .sort((a, b) => a.t - b.t)
      .map((f) => (f.i === "linear" ? [f.t, round(f.v)] : [f.t, round(f.v), f.i]));
  }
  const data = { format: `${DOMAIN}.pattern`, version: 2, name: draft.name, loop: draft.loop, tracks };
  if (draft.author) data.author = draft.author;
  if (draft.tags && draft.tags.length) data.tags = draft.tags;
  return data;
}

function round(value) {
  return Math.round(value * 1000) / 1000;
}

function clamp(value, low, high) {
  return Math.min(high, Math.max(low, value));
}

function escapeHtml(text) {
  return String(text).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}

// -- the panel ------------------------------------------------------------------------

const STYLE = `
:host { display: block; height: 100%; background: var(--primary-background-color); color: var(--primary-text-color); font-family: var(--paper-font-body1_-_font-family, inherit); font-size: 14px; }
* { box-sizing: border-box; }
.toolbar { display: flex; align-items: center; gap: 8px; height: var(--header-height, 56px); padding: 0 12px; background: var(--app-header-background-color, var(--primary-color)); color: var(--app-header-text-color, white); }
.toolbar .title { font-size: 20px; flex: 1; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.toolbar select, .toolbar button { color: inherit; background: transparent; border-color: currentColor; max-width: 45vw; }
.toolbar option { color: var(--primary-text-color); background: var(--card-background-color); }
.layout { display: grid; grid-template-columns: 260px minmax(0, 1fr); height: calc(100% - var(--header-height, 56px)); }
.layout.narrow { grid-template-columns: minmax(0, 1fr); grid-template-rows: auto minmax(0, 1fr); }
aside { border-right: 1px solid var(--divider-color); overflow-y: auto; padding: 12px; background: var(--card-background-color); }
.narrow aside { border-right: none; border-bottom: 1px solid var(--divider-color); max-height: 40vh; }
main { overflow: auto; padding: 16px; }
input, select, button { font: inherit; color: var(--primary-text-color); background: var(--card-background-color); border: 1px solid var(--divider-color); border-radius: 8px; height: 34px; padding: 0 10px; }
button { cursor: pointer; }
button:hover:not(:disabled) { border-color: var(--primary-color); }
button.primary { background: var(--primary-color); color: var(--text-primary-color, white); border-color: var(--primary-color); }
button:disabled { opacity: .5; cursor: default; }
.search { width: 100%; margin-bottom: 8px; }
.group { margin: 12px 0 4px; font-size: 12px; color: var(--secondary-text-color); text-transform: none; }
.item { padding: 6px 10px; border-radius: 8px; cursor: pointer; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.item:hover { background: var(--secondary-background-color); }
.item.selected { background: var(--primary-color); color: var(--text-primary-color, white); }
.row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-bottom: 12px; }
.grow { flex: 1; min-width: 140px; }
.card { background: var(--card-background-color); border-radius: var(--ha-card-border-radius, 12px); border: 1px solid var(--divider-color); padding: 12px; margin-bottom: 12px; }
.lane-head { display: flex; align-items: center; justify-content: space-between; margin: 4px 0; font-size: 13px; color: var(--secondary-text-color); }
.lanes { overflow-x: auto; }
svg.lane { display: block; touch-action: none; user-select: none; background: var(--secondary-background-color); border-radius: 8px; cursor: crosshair; }
svg.lane.readonly { cursor: default; }
.curve { fill: none; stroke: var(--primary-color); stroke-width: 2; }
.area { fill: var(--primary-color); opacity: .12; }
.point { fill: var(--primary-color); stroke: var(--card-background-color); stroke-width: 2; cursor: grab; }
.point.selected { fill: var(--accent-color, #ff9800); r: 8; }
.midline { stroke: var(--divider-color); stroke-dasharray: 4 4; }
.grid { stroke: var(--divider-color); stroke-width: 1; }
.label { fill: var(--secondary-text-color); font-size: 11px; }
.cursor { stroke: var(--error-color, #db4437); stroke-width: 2; }
.notice { padding: 10px 12px; border-radius: 8px; background: var(--secondary-background-color); color: var(--secondary-text-color); margin-bottom: 12px; }
.hint { font-size: 12px; color: var(--secondary-text-color); }
.empty { padding: 48px 16px; text-align: center; color: var(--secondary-text-color); }
.small { height: 30px; padding: 0 8px; font-size: 13px; }
label.check { display: inline-flex; align-items: center; gap: 6px; }
label.check input { height: auto; }
`;

class LovensePatternStudio extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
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
    this._preview = null; // {deviceId, startPerf, startPos, tempo, duration, loop}
    this._previewTimer = null;
    this._previewSync = null;
    this._raf = null;
    this._drag = null;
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
    this.shadowRoot.querySelector(".layout")?.classList.toggle("narrow", !!narrow);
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
  }

  // -- helpers -------------------------------------------------------------------

  _t(key) {
    const language = (this._hass?.locale?.language || this._hass?.language || "en").slice(0, 2);
    return (STRINGS[language] || STRINGS.en)[key] || STRINGS.en[key] || key;
  }

  _ws(type, data = {}) {
    return this._hass.callWS({ type: `${DOMAIN}/${type}`, ...data });
  }

  _toast(message) {
    this.dispatchEvent(
      new CustomEvent("hass-notification", { detail: { message }, bubbles: true, composed: true })
    );
  }

  _fail(err) {
    console.error("Pattern Studio:", err);
    this._toast(err?.message || this._t("error"));
  }

  get _editable() {
    return !this._item || this._item.editable;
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
  }

  // -- rendering -------------------------------------------------------------------

  _renderShell() {
    this.shadowRoot.innerHTML = `
      <style>${STYLE}</style>
      <div class="toolbar">
        <span class="menu"></span>
        <span class="title">Pattern Studio</span>
        <select class="toys small" aria-label="toy"></select>
        <button class="preview small"></button>
      </div>
      <div class="layout ${this._narrow ? "narrow" : ""}">
        <aside>
          <input class="search" type="search">
          <div class="list"></div>
        </aside>
        <main></main>
      </div>`;
    const menu = document.createElement("ha-menu-button");
    menu.hass = this._hass;
    menu.narrow = this._narrow;
    this._menuButton = menu;
    this.shadowRoot.querySelector(".menu").append(menu);

    const search = this.shadowRoot.querySelector(".search");
    search.placeholder = this._t("search");
    search.addEventListener("input", () => {
      this._search = search.value.trim().toLowerCase();
      this._renderLibrary();
    });
    this.shadowRoot.querySelector(".list").addEventListener("click", (event) => {
      const target = event.target.closest("[data-id]");
      if (target) this._select(target.dataset.id);
      if (event.target.closest(".new")) this._newPattern();
    });
    const toys = this.shadowRoot.querySelector(".toys");
    toys.addEventListener("focus", () => this._loadToys());
    toys.addEventListener("change", () => {
      if (this._preview) this._stopPreview();
      this._toyId = toys.value;
    });
    this.shadowRoot
      .querySelector(".preview")
      .addEventListener("click", () => (this._preview ? this._stopPreview() : this._startPreview()));
    this._renderToolbar();
    this._renderLibrary();
    this._renderEditor();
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
    let html = `<button class="new small" style="width:100%">+ ${escapeHtml(this._t("new"))}</button>`;
    for (const [category, items] of Object.entries(groups)) {
      if (!items.length) continue;
      html += `<div class="group">${escapeHtml(this._t(`category_${category}`))}</div>`;
      html += items
        .map(
          (item) =>
            `<div class="item ${item.id === this._selectedId ? "selected" : ""}" data-id="${escapeHtml(item.id)}" title="${escapeHtml(item.name)}">${escapeHtml(item.name)}</div>`
        )
        .join("");
    }
    list.innerHTML = html;
  }

  _renderEditor() {
    const main = this.shadowRoot.querySelector("main");
    if (!this._draft) {
      main.innerHTML = `<div class="empty">${escapeHtml(this._t("empty"))}</div>`;
      this._renderToolbar();
      return;
    }
    const editable = this._editable;
    const missing = TRACK_TYPES.filter((kind) => !(kind in this._draft.tracks));
    main.innerHTML = `
      ${editable ? "" : `<div class="notice">${escapeHtml(this._t("read_only"))}</div>`}
      <div class="row">
        <input class="name grow" aria-label="${escapeHtml(this._t("name"))}" placeholder="${escapeHtml(this._t("name"))}" value="${escapeHtml(this._draft.name)}" ${editable ? "" : "disabled"}>
        <label class="check"><input type="checkbox" class="loop" ${this._draft.loop ? "checked" : ""} ${editable ? "" : "disabled"}>${escapeHtml(this._t("loop"))}</label>
        ${editable ? `<button class="save primary" ${this._dirty ? "" : "disabled"}>${escapeHtml(this._t("save"))}</button>` : ""}
        <button class="duplicate">${escapeHtml(this._t("duplicate"))}</button>
        ${editable && this._item ? `<button class="delete">${escapeHtml(this._t("delete"))}</button>` : ""}
      </div>
      <div class="card">
        <div class="row" style="margin-bottom:4px">
          <span class="hint grow">${escapeHtml(editable ? this._t("hint") : "")}</span>
          <span class="hint length"></span>
          <button class="small zoom-out" aria-label="${escapeHtml(this._t("zoom_out"))}">−</button>
          <button class="small zoom-in" aria-label="${escapeHtml(this._t("zoom_in"))}">+</button>
          ${
            editable && missing.length
              ? `<select class="small add-track"><option value="">${escapeHtml(this._t("add_track"))}</option>${missing
                  .map((kind) => `<option value="${kind}">${escapeHtml(this._t(`track_${kind}`))}</option>`)
                  .join("")}</select>`
              : ""
          }
        </div>
        <div class="lanes"></div>
      </div>
      <div class="card props"></div>`;

    main.querySelector(".name")?.addEventListener("input", (event) => {
      this._draft.name = event.target.value;
      this._changed();
    });
    main.querySelector(".loop")?.addEventListener("change", (event) => {
      this._draft.loop = event.target.checked;
      this._changed();
    });
    main.querySelector(".save")?.addEventListener("click", () => this._save());
    main.querySelector(".duplicate").addEventListener("click", () => this._duplicate());
    main.querySelector(".delete")?.addEventListener("click", () => this._delete());
    main.querySelector(".zoom-in").addEventListener("click", () => this._setZoom(this._zoom * 1.5));
    main.querySelector(".zoom-out").addEventListener("click", () => this._setZoom(this._zoom / 1.5));
    main.querySelector(".add-track")?.addEventListener("change", (event) => {
      const kind = event.target.value;
      if (!kind) return;
      const end = duration(this._draft);
      const low = SIGNED.has(kind) ? 0 : 0.5;
      this._draft.tracks[kind] = [
        { t: 0, v: low, i: "linear" },
        { t: end, v: low, i: "linear" },
      ];
      this._changed();
      this._renderEditor();
    });
    this._renderLanes();
    this._renderProps();
    this._renderToolbar();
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
    const viewMs = Math.max(5000, duration(this._draft) * 1.15);
    this._geometry = { width, viewMs };
    const editable = this._editable;
    const tracks = Object.keys(this._draft.tracks).sort(
      (a, b) => TRACK_TYPES.indexOf(kindOf(a)) - TRACK_TYPES.indexOf(kindOf(b)) || a.localeCompare(b)
    );
    container.innerHTML = tracks
      .map((track) => {
        const kind = kindOf(track);
        const index = track.includes(":") ? ` ${Number(track.split(":")[1]) + 1}` : "";
        const removable = editable && tracks.length > 1;
        return `
        <div class="lane-head">
          <span>${escapeHtml(this._t(`track_${kind}`))}${index}</span>
          ${removable ? `<button class="small remove-track" data-track="${escapeHtml(track)}">${escapeHtml(this._t("remove_track"))}</button>` : ""}
        </div>
        <svg class="lane ${editable ? "" : "readonly"}" data-track="${escapeHtml(track)}" width="${width}" height="${LANE_HEIGHT}" viewBox="0 0 ${width} ${LANE_HEIGHT}">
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
    const length = this.shadowRoot.querySelector(".length");
    if (length) length.textContent = this._lengthText();
    this._drawCursor();
  }

  _lengthText() {
    return `${this._t("length")}: ${(duration(this._draft) / 1000).toFixed(1)} ${this._t("seconds")}`;
  }

  _y(track, value) {
    const norm = signed(track) ? (value + 1) / 2 : value;
    return LANE_PAD + (1 - norm) * (LANE_HEIGHT - 2 * LANE_PAD);
  }

  _laneSvg(track, width, viewMs) {
    const frames = this._draft.tracks[track];
    const x = (time) => (time / viewMs) * width;
    let grid = "";
    const step = viewMs > 60000 ? 10000 : viewMs > 20000 ? 5000 : 1000;
    for (let time = 0; time <= viewMs; time += step) {
      grid += `<line class="grid" x1="${x(time)}" y1="0" x2="${x(time)}" y2="${LANE_HEIGHT}"/>`;
      grid += `<text class="label" x="${x(time) + 3}" y="${LANE_HEIGHT - 3}">${time / 1000} ${this._t("seconds")}</text>`;
    }
    const mid = signed(track) ? `<line class="midline" x1="0" y1="${this._y(track, 0)}" x2="${width}" y2="${this._y(track, 0)}"/>` : "";
    const end = frames.length ? frames[frames.length - 1].t : 0;
    let path = "";
    for (let px = 0; px <= Math.min(width, x(end)); px += 2) {
      path += `${px ? "L" : "M"}${px.toFixed(1)} ${this._y(track, sample(frames, (px / width) * viewMs)).toFixed(1)} `;
    }
    const base = this._y(track, 0);
    const area = path ? `<path class="area" d="${path} L${Math.min(width, x(end)).toFixed(1)} ${base} L0 ${base} Z"/>` : "";
    const points = frames
      .map(
        (frame, index) =>
          `<circle class="point ${this._selected?.frame === frame ? "selected" : ""}" data-index="${index}" cx="${x(frame.t)}" cy="${this._y(track, frame.v)}" r="6"/>`
      )
      .join("");
    return `${grid}${mid}${area}<path class="curve" d="${path}"/>${points}<line class="cursor" x1="-10" y1="0" x2="-10" y2="${LANE_HEIGHT}"/>`;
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
    const { track, frame } = selected;
    const low = signed(track) ? -100 : 0;
    props.innerHTML = `
      <div class="row" style="margin:0">
        <strong>${escapeHtml(this._t("point"))}</strong>
        <label>${escapeHtml(this._t("time"))} <input class="p-time" type="number" min="0" step="0.05" style="width:90px" value="${(frame.t / 1000).toFixed(2)}"></label>
        <label>${escapeHtml(this._t("value"))} <input class="p-value" type="number" min="${low}" max="100" step="1" style="width:80px" value="${Math.round(frame.v * 100)}"></label>
        <select class="p-interp">${INTERPOLATIONS.map(
          (interp) => `<option value="${interp}" ${frame.i === interp ? "selected" : ""}>${escapeHtml(this._t(`interp_${interp}`))}</option>`
        ).join("")}</select>
        <button class="p-delete">${escapeHtml(this._t("delete"))}</button>
      </div>`;
    props.querySelector(".p-time").addEventListener("change", (event) => {
      frame.t = Math.max(0, Math.round((Number(event.target.value) * 1000) / GRID_MS) * GRID_MS);
      this._sortTrack(track);
      this._changed();
    });
    props.querySelector(".p-value").addEventListener("change", (event) => {
      frame.v = clamp(Number(event.target.value) / 100, low / 100, 1);
      this._changed();
    });
    props.querySelector(".p-interp").addEventListener("change", (event) => {
      frame.i = event.target.value;
      this._changed();
    });
    props.querySelector(".p-delete").addEventListener("click", () => this._deleteSelected());
  }

  // -- lane interaction --------------------------------------------------------------

  _pointerToValue(svg, track, event) {
    const rect = svg.getBoundingClientRect();
    const { width, viewMs } = this._geometry;
    const px = ((event.clientX - rect.left) / rect.width) * width;
    const py = ((event.clientY - rect.top) / rect.height) * LANE_HEIGHT;
    const time = Math.max(0, Math.round(((px / width) * viewMs) / GRID_MS) * GRID_MS);
    let norm = 1 - (py - LANE_PAD) / (LANE_HEIGHT - 2 * LANE_PAD);
    norm = clamp(norm, 0, 1);
    const value = signed(track) ? norm * 2 - 1 : norm;
    return { time, value: Math.round(value * 100) / 100 };
  }

  _bindLane(svg) {
    const track = svg.dataset.track;
    if (!this._editable) return;
    svg.addEventListener("pointerdown", (event) => {
      if (event.button !== 0) return;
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
      svg.setPointerCapture(event.pointerId);
      this._renderProps();
      this._redrawLane(track);
      event.preventDefault();
    });
    svg.addEventListener("pointermove", (event) => {
      const drag = this._drag;
      if (!drag || drag.pointerId !== event.pointerId) return;
      const { time, value } = this._pointerToValue(svg, track, event);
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
      this._renderLanes();
      this._renderProps();
      if (drag.moved) this._changed();
    };
    svg.addEventListener("pointerup", end);
    svg.addEventListener("pointercancel", end);
    svg.addEventListener("dblclick", (event) => {
      const circle = event.target.closest("circle.point");
      if (!circle) return;
      const frame = this._draft.tracks[track][Number(circle.dataset.index)];
      this._selected = { track, frame };
      this._deleteSelected();
    });
  }

  _redrawLane(track) {
    const svg = [...this.shadowRoot.querySelectorAll("svg.lane")].find((lane) => lane.dataset.track === track);
    if (!svg) return;
    svg.innerHTML = this._laneSvg(track, this._geometry.width, this._geometry.viewMs);
    const length = this.shadowRoot.querySelector(".length");
    if (length) length.textContent = this._lengthText();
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
    if (!this.isConnected || !this._selected || !this._editable) return;
    const path = event.composedPath();
    if (path.some((node) => node instanceof HTMLInputElement || node instanceof HTMLSelectElement)) return;
    const { frame, track } = this._selected;
    const low = signed(track) ? -1 : 0;
    let handled = true;
    if (event.key === "Delete" || event.key === "Backspace") this._deleteSelected();
    else if (event.key === "ArrowLeft") frame.t = Math.max(0, frame.t - GRID_MS);
    else if (event.key === "ArrowRight") frame.t += GRID_MS;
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
    this._zoom = clamp(zoom, 1, 40);
    this._renderLanes();
  }

  // -- library actions -----------------------------------------------------------------

  _confirmDiscard() {
    return !this._dirty || window.confirm(this._t("discard"));
  }

  async _select(id) {
    if (id === this._selectedId || !this._confirmDiscard()) return;
    try {
      const result = await this._ws("patterns/get", { pattern_id: id });
      this._selectedId = id;
      this._item = this._library.find((item) => item.id === id) || result;
      this._draft = fromDict(result.pattern);
      this._dirty = false;
      this._selected = null;
      this._zoom = 1;
      this._renderLibrary();
      this._renderEditor();
      this._syncPreview();
    } catch (err) {
      this._fail(err);
    }
  }

  _newPattern() {
    if (!this._confirmDiscard()) return;
    this._selectedId = null;
    this._item = null;
    this._draft = {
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
    };
    this._dirty = true;
    this._selected = null;
    this._zoom = 1;
    this._renderLibrary();
    this._renderEditor();
  }

  _duplicate() {
    if (!this._draft) return;
    const copy = fromDict(toDict(this._draft));
    copy.name = `${this._draft.name} (${this._t("copy_suffix")})`;
    this._selectedId = null;
    this._item = null;
    this._draft = copy;
    this._dirty = true;
    this._selected = null;
    this._renderLibrary();
    this._renderEditor();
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
    if (!this._item?.editable || !window.confirm(this._t("confirm_delete"))) return;
    try {
      await this._ws("patterns/delete", { pattern_id: this._item.id });
      this._selectedId = null;
      this._item = null;
      this._draft = null;
      this._dirty = false;
      this._selected = null;
      if (this._preview) this._stopPreview();
      await this._loadLibrary();
      this._renderEditor();
      this._toast(this._t("deleted"));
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
    this.shadowRoot.querySelectorAll("line.cursor").forEach((line) => {
      const x = position == null || !geometry ? -10 : (position / geometry.viewMs) * geometry.width;
      line.setAttribute("x1", x);
      line.setAttribute("x2", x);
    });
  }
}

if (!customElements.get("lovense-pattern-studio")) {
  customElements.define("lovense-pattern-studio", LovensePatternStudio);
}
