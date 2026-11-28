// The studio's control screen: "Simple" (each channel by hand) and "Patterns"
// (a player with the library). It reads the toy's entities from hass.states
// and changes them with the usual entity actions, so it always agrees with
// every dashboard. Which entity plays which role comes from the
// lovense_wevibe/toy WebSocket command.

import { CATEGORY_COLORS, DOMAIN, escapeHtml, kindOf, sample, trackColor } from "./studio-model.js";
import { createSelect } from "./studio-select.js";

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
.ctl.offline .live { opacity: .45; pointer-events: none; filter: saturate(.4); transition: opacity .3s, filter .3s; }
.offline-note { display: none; padding: 14px 18px; border-radius: 18px; background: color-mix(in srgb, var(--accent-a) 12%, var(--card-background-color)); }
.ctl.offline .offline-note { display: block; animation: pop .3s var(--ease); }
/* hero with the breathing orb */
.hero { display: flex; align-items: center; gap: 20px; background: linear-gradient(135deg, color-mix(in srgb, var(--accent-a) 22%, var(--card-background-color)), color-mix(in srgb, var(--accent-b) 18%, var(--card-background-color))); }
.orb { --level: 0; position: relative; width: 92px; height: 92px; flex: none; border-radius: 50%; background: radial-gradient(circle at 35% 30%, #fff8, transparent 45%), linear-gradient(135deg, var(--accent-a), var(--accent-b)); box-shadow: 0 0 calc(12px + 36px * var(--level)) color-mix(in srgb, var(--accent-b) 60%, transparent); transform: scale(calc(.88 + .12 * var(--level))); transition: transform .4s var(--ease), box-shadow .4s; }
.orb::before, .orb::after { content: ""; position: absolute; inset: -6px; border-radius: 50%; border: 2px solid color-mix(in srgb, var(--accent-a) 55%, transparent); opacity: 0; }
.orb.on::before { animation: ring calc(2.6s - 1.6s * var(--level)) ease-out infinite; }
.orb.on::after { animation: ring calc(2.6s - 1.6s * var(--level)) ease-out infinite; animation-delay: calc(1.3s - .8s * var(--level)); }
.orb .orb-value { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; color: white; font-size: 22px; font-weight: 600; text-shadow: 0 1px 6px rgba(0, 0, 0, .25); }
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
.chan-head .value { font-variant-numeric: tabular-nums; color: var(--secondary-text-color); min-width: 48px; text-align: right; }
/* range sliders */
.rng { --c: var(--primary-color); --track: linear-gradient(90deg, var(--c) var(--fill, 0%), var(--secondary-background-color) var(--fill, 0%)); -webkit-appearance: none; appearance: none; width: 100%; height: 30px; padding: 0; margin: 0; border: none; background: transparent; cursor: pointer; box-shadow: none; }
.rng:focus { box-shadow: none; }
.rng::-webkit-slider-runnable-track { height: 12px; border-radius: 999px; background: var(--track); }
.rng::-webkit-slider-thumb { -webkit-appearance: none; width: 28px; height: 28px; margin-top: -8px; border-radius: 50%; background: #fff; border: none; box-shadow: 0 2px 8px rgba(0, 0, 0, .3), 0 0 0 5px color-mix(in srgb, var(--c) 30%, transparent); transition: transform .15s var(--ease), box-shadow .15s; }
.rng:active::-webkit-slider-thumb, .rng:focus-visible::-webkit-slider-thumb { transform: scale(1.12); box-shadow: 0 2px 10px rgba(0, 0, 0, .35), 0 0 0 8px color-mix(in srgb, var(--c) 28%, transparent); }
.rng::-moz-range-track { height: 12px; border-radius: 999px; background: var(--track); }
.rng::-moz-range-thumb { width: 28px; height: 28px; border-radius: 50%; background: #fff; border: none; box-shadow: 0 2px 8px rgba(0, 0, 0, .3), 0 0 0 5px color-mix(in srgb, var(--c) 30%, transparent); }
.slider-line { display: grid; grid-template-columns: 110px minmax(0, 1fr) 52px; align-items: center; gap: 12px; }
.slider-line .value { text-align: right; font-variant-numeric: tabular-nums; color: var(--secondary-text-color); }
/* toggles */
.tog { --c: var(--primary-color); position: relative; width: 52px; height: 30px; padding: 0; border-radius: 999px; border: none; background: var(--secondary-background-color); box-shadow: inset 0 0 0 1px var(--divider-color); transition: background-color .25s; flex: none; }
.tog::after { content: ""; position: absolute; top: 3px; left: 3px; width: 24px; height: 24px; border-radius: 50%; background: #fff; box-shadow: 0 1px 4px rgba(0, 0, 0, .3); transition: transform .25s var(--ease); }
.tog[aria-checked="true"] { background: var(--c); box-shadow: none; }
.tog[aria-checked="true"]::after { transform: translateX(22px); }
.tog:hover:not(:disabled) { background: color-mix(in srgb, var(--c) 30%, var(--secondary-background-color)); }
.tog[aria-checked="true"]:hover:not(:disabled) { background: color-mix(in srgb, var(--c) 85%, black); }
/* now playing */
.now { display: grid; gap: 14px; overflow: hidden; }
.now-art { position: relative; height: 120px; border-radius: 18px; background: var(--secondary-background-color); overflow: hidden; }
.now-art svg { width: 100%; height: 100%; display: block; }
.now-art .playhead { stroke: #fff; stroke-width: 2; filter: drop-shadow(0 0 6px rgba(255, 255, 255, .8)); }
.now-art .art-curve { fill: none; stroke-width: 2.2; stroke-linecap: round; opacity: .9; }
.now-art .idle-wave { fill: none; stroke: color-mix(in srgb, var(--accent-a) 40%, transparent); stroke-width: 3; stroke-dasharray: 60 300; animation: flow 4s linear infinite; }
.now-title { font-size: 20px; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.progress { display: grid; grid-template-columns: 44px 1fr 44px; align-items: center; gap: 10px; font-size: 12px; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
.progress .bar { height: 6px; border-radius: 999px; background: var(--secondary-background-color); overflow: hidden; }
.progress .bar i { display: block; height: 100%; width: 0; border-radius: inherit; background: linear-gradient(90deg, var(--accent-a), var(--accent-b)); transition: width .25s linear; }
.transport { display: flex; align-items: center; justify-content: center; gap: 14px; }
.transport button { width: 48px; height: 48px; padding: 0; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center; border: none; background: transparent; color: var(--primary-text-color); }
.transport button.toggled { color: var(--primary-color); background: color-mix(in srgb, var(--primary-color) 12%, transparent); }
.transport button.big { width: 68px; height: 68px; color: white; background: linear-gradient(135deg, var(--accent-a), var(--accent-b)); box-shadow: 0 6px 20px color-mix(in srgb, var(--accent-b) 45%, transparent); }
.transport button.big:hover:not(:disabled) { filter: brightness(1.08); background: linear-gradient(135deg, var(--accent-a), var(--accent-b)); }
/* library list */
.lib-tools { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin: 10px 0; }
.lib-tools .search { flex: 1; min-width: 160px; margin: 0; }
.chips { display: flex; gap: 6px; flex-wrap: wrap; }
.chips button { border-radius: 999px; height: 32px; }
.chips button.on { background: var(--primary-color); color: var(--text-primary-color, white); border-color: var(--primary-color); }
.lib { display: grid; gap: 4px; max-height: 420px; overflow-y: auto; scrollbar-width: thin; padding-right: 4px; }
.lib-row { display: flex; align-items: center; gap: 12px; padding: 6px 12px; min-height: 44px; border-radius: 14px; cursor: pointer; transition: background-color .15s, transform .15s; }
.lib-row:hover { background: var(--secondary-background-color); }
.lib-row:active { transform: scale(.99); }
.lib-row.current { background: color-mix(in srgb, var(--row-color) 16%, transparent); }
.lib-row .name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.lib-row .len { color: var(--secondary-text-color); font-size: 12px; font-variant-numeric: tabular-nums; }
.lib-row .edit { width: 32px; height: 32px; padding: 0; border-radius: 50%; border: none; background: transparent; display: inline-flex; align-items: center; justify-content: center; color: var(--secondary-text-color); opacity: 0; }
.lib-row:hover .edit, .lib-row .edit:focus-visible { opacity: 1; }
.eq { display: inline-flex; align-items: flex-end; gap: 2px; width: 14px; height: 14px; }
.eq i { width: 3px; background: var(--row-color); border-radius: 2px; animation: eq 1s ease-in-out infinite; }
.eq i:nth-child(2) { animation-delay: -.3s; } .eq i:nth-child(3) { animation-delay: -.6s; }
.paused .eq i { animation-play-state: paused; }
@keyframes eq { 0%, 100% { height: 25%; } 50% { height: 100%; } }
.chan-line { grid-template-columns: auto 110px minmax(0, 1fr) 52px; }
@media (max-width: 640px) {
  .ctl .card { padding: 16px; border-radius: 20px; }
  .slider-line { grid-template-columns: 112px minmax(0, 1fr) 44px; gap: 10px; }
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
  .lib-row .edit { opacity: 1; }
  .now-art { height: 96px; }
}
`;

const fmt = (seconds) => {
  if (!Number.isFinite(seconds)) return "–:––";
  const s = Math.max(0, Math.round(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
};

export class ToyControl {
  constructor({ t, ws, hass, toast, fail, library, onEdit }) {
    this.t = t;
    this.ws = ws;
    this.hass = hass; // () => hass
    this.toast = toast;
    this.fail = fail;
    this.library = library; // () => [summaries]
    this.onEdit = onEdit;
    this.toy = null;
    this.map = null;
    this.mode = null;
    this.container = null;
    this.dragging = new Set();
    this.lastOn = {};
    this.throttle = {};
    this.filter = "all";
    this.search = "";
    this.art = { id: null, pattern: null };
    this.raf = null;
  }

  // -- data -------------------------------------------------------------------------

  async setToy(toy) {
    this.toy = toy;
    this.map = null;
    if (!toy) return;
    try {
      this.map = await this.ws("toy", { device_id: toy.device_id });
    } catch (err) {
      this.fail(err);
    }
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

  // -- rendering --------------------------------------------------------------------

  render(container, mode) {
    this.container = container;
    this.mode = mode;
    cancelAnimationFrame(this.raf);
    if (!this.toy || !this.map) {
      container.innerHTML = `<div class="ctl"><div class="card"><div class="sub">${escapeHtml(this.t(this.toy ? "connecting_hint" : "no_toys_hint"))}</div></div></div>`;
      return;
    }
    container.innerHTML = mode === "simple" ? this.simpleHtml() : this.patternsHtml();
    this.mountTimer(container.querySelector(".timer-slot"));
    this.bind(container);
    this.update();
    if (mode === "patterns") this.tick();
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
        <div class="orb"><span class="orb-value"></span></div>
        <div class="hero-text">
          <div class="name">${escapeHtml(this.toy.name)}</div>
          <div class="sub">${escapeHtml(t("simple_hint"))}</div>
          <div class="timer-slot" style="margin-top:8px"></div>
        </div>
        <div class="quick live">
          ${["off", "soft", "medium", "strong"].map((q) => `<button class="small" data-quick="${q}">${escapeHtml(t(`quick_${q}`))}</button>`).join("")}
        </div>
      </div>
      <div class="offline-note">${escapeHtml(t("connecting_hint"))}</div>
      <div class="ctl-grid">${cards}</div>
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
          `<div class="slider-line"><span>${escapeHtml(t(label))}</span>${this.slider(this.ent(role), { label: t(label) })}<span class="value" data-value="${escapeHtml(this.ent(role))}"></span></div>`
      )
      .join("");
    const channelCards = kinds.length
      ? `<div class="card live"><h3>${escapeHtml(t("channels"))}</h3><div class="sub" style="margin-bottom:12px">${escapeHtml(t("channels_hint"))}</div>
        ${kinds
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
    const chips = ["all", "user", "generated", "pack"]
      .map((c) => `<button class="small ${this.filter === c ? "on" : ""}" data-filter="${c}">${escapeHtml(t(c === "all" ? "all" : `category_${c}`))}</button>`)
      .join("");
    return `<div class="ctl">
      <div class="offline-note">${escapeHtml(t("connecting_hint"))}</div>
      <div class="ctl-grid">
        <div class="card now live">
          <div class="now-art"><svg viewBox="0 0 600 120" preserveAspectRatio="none"></svg></div>
          <div><div class="sub" data-now-label>${escapeHtml(t("now_playing"))}</div><div class="now-title" data-title></div></div>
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
        <div class="card live" style="display:grid;gap:14px;align-content:start">
          ${settings}
          ${player ? `<div class="slider-line"><span>${escapeHtml(t("volume"))}</span><input class="rng" type="range" data-volume="${escapeHtml(player)}" min="0" max="100" step="1" aria-label="${escapeHtml(t("volume"))}"><span class="value" data-volume-value></span></div>` : ""}
        </div>
      </div>
      ${channelCards}
      <div class="card">
        <h3>${escapeHtml(t("library"))}</h3>
        <div class="lib-tools"><input class="search lib-search" type="search" placeholder="${escapeHtml(t("search"))}" value="${escapeHtml(this.search)}"><div class="chips">${chips}</div></div>
        <div class="lib"></div>
      </div>
    </div>`;
  }

  renderLibrary() {
    const list = this.container?.querySelector(".lib");
    if (!list) return;
    const playing = this.st(this.ent("pattern_player"));
    const current = playing?.attributes?.media_content_id;
    this.libraryKey = `${current}|${playing?.state}`;
    const query = this.search.toLowerCase();
    const items = this.library().filter(
      (item) => (this.filter === "all" || item.category === this.filter) && (!query || item.name.toLowerCase().includes(query))
    );
    list.innerHTML = items
      .map((item) => {
        const color = CATEGORY_COLORS[item.category] || CATEGORY_COLORS.pack;
        const isCurrent = item.id === current;
        return `<div class="lib-row ${isCurrent ? "current" : ""} ${playing?.state === "paused" ? "paused" : ""}" data-play="${escapeHtml(item.id)}" style="--row-color:${color}">
          ${isCurrent ? `<span class="eq"><i></i><i></i><i></i></span>` : `<span class="dot" style="background:${color}"></span>`}
          <span class="name">${escapeHtml(item.name)}</span>
          <span class="len">${fmt((item.duration_ms || 0) / 1000)}</span>
          <button class="edit" data-edit="${escapeHtml(item.id)}" title="${escapeHtml(this.t("edit"))}">${icon("edit", 18)}</button>
        </div>`;
      })
      .join("");
  }

  bind(container) {
    container.addEventListener("input", (event) => {
      const target = event.target;
      if (target.dataset.entity) {
        this.dragging.add(target.dataset.entity);
        this.paintSlider(target);
        this.setNumber(target.dataset.entity, target.value);
      } else if (target.dataset.volume) {
        this.dragging.add("volume");
        this.paintSlider(target);
      } else if (target.classList.contains("lib-search")) {
        this.search = target.value;
        this.renderLibrary();
      }
    });
    container.addEventListener("change", (event) => {
      const target = event.target;
      if (target.dataset.entity) {
        this.setNumber(target.dataset.entity, target.value, true);
        setTimeout(() => this.dragging.delete(target.dataset.entity), 400);
      } else if (target.dataset.volume) {
        this.call("media_player", "volume_set", { entity_id: target.dataset.volume, volume_level: Number(target.value) / 100 });
        setTimeout(() => this.dragging.delete("volume"), 400);
      }
    });
    container.addEventListener("click", (event) => {
      const el = event.target.closest("button, .lib-row");
      if (!el) return;
      const player = this.ent("pattern_player");
      if (el.dataset.toggleLevel) {
        const entity = el.dataset.toggleLevel;
        const state = this.st(entity);
        const value = Number(state?.state) || 0;
        if (value) {
          this.lastOn[entity] = value;
          this.call("number", "set_value", { entity_id: entity, value: 0 });
        } else {
          const max = Number(state?.attributes?.max ?? 20);
          this.call("number", "set_value", { entity_id: entity, value: this.lastOn[entity] || Math.round(max / 2) });
        }
      } else if (el.dataset.switch) {
        const on = this.st(el.dataset.switch)?.state === "on";
        this.call("switch", on ? "turn_off" : "turn_on", { entity_id: el.dataset.switch });
      } else if (el.dataset.quick) {
        const share = { off: 0, soft: 0.25, medium: 0.5, strong: 1 }[el.dataset.quick];
        for (const output of this.map.outputs || []) {
          if (!output.level) continue;
          const max = Number(this.st(output.level)?.attributes?.max ?? output.range[1]);
          this.call("number", "set_value", { entity_id: output.level, value: Math.round(max * share) });
        }
      } else if (el.dataset.media && player) {
        const state = this.st(player);
        const service = {
          play_pause: "media_play_pause",
          next: "media_next_track",
          previous: "media_previous_track",
        }[el.dataset.media];
        if (service) this.call("media_player", service, { entity_id: player });
        if (el.dataset.media === "shuffle") this.call("media_player", "shuffle_set", { entity_id: player, shuffle: !state?.attributes?.shuffle });
        if (el.dataset.media === "repeat") {
          const order = ["off", "all", "one"];
          const next = order[(order.indexOf(state?.attributes?.repeat || "off") + 1) % order.length];
          this.call("media_player", "repeat_set", { entity_id: player, repeat: next });
        }
      } else if (el.dataset.filter) {
        this.filter = el.dataset.filter;
        container.querySelectorAll("[data-filter]").forEach((b) => b.classList.toggle("on", b === el));
        this.renderLibrary();
      } else if (el.dataset.edit) {
        event.stopPropagation();
        this.onEdit?.(el.dataset.edit);
      } else if (el.dataset.play && player) {
        this.call("media_player", "play_media", { entity_id: player, media_content_id: el.dataset.play, media_content_type: "music" });
      }
    });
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

  paintSlider(input) {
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
    const label = this.container?.querySelector(`[data-value="${CSS.escape(input.dataset.entity || "")}"]`);
    if (label) label.textContent = this.formatValue(input);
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
      button.setAttribute("aria-checked", String(this.st(button.dataset.switch)?.state === "on"));
    });
    // the orb breathes with the average output
    const orb = root.querySelector(".orb");
    if (orb) {
      const shares = (this.map.outputs || [])
        .filter((o) => o.level)
        .map((o) => {
          const state = this.st(o.level);
          const max = Number(state?.attributes?.max) || 1;
          return Math.abs(Number(state?.state) || 0) / max;
        });
      const level = shares.length ? Math.max(...shares) : 0;
      orb.style.setProperty("--level", level.toFixed(2));
      orb.classList.toggle("on", level > 0);
      orb.querySelector(".orb-value").textContent = `${Math.round(level * 100)}%`;
    }
    const player = this.st(this.ent("pattern_player"));
    if (player && this.mode === "patterns") {
      const playing = player.state === "playing";
      const play = root.querySelector('[data-media="play_pause"]');
      if (play) {
        play.innerHTML = icon(playing ? "pause" : "play", 34);
        play.title = this.t(playing ? "pause" : "play");
      }
      root.querySelector('[data-media="shuffle"]')?.classList.toggle("toggled", !!player.attributes.shuffle);
      const repeat = root.querySelector('[data-media="repeat"]');
      if (repeat) {
        repeat.classList.toggle("toggled", (player.attributes.repeat || "off") !== "off");
        repeat.innerHTML = icon(player.attributes.repeat === "one" ? "repeat_one" : "repeat");
      }
      const title = root.querySelector("[data-title]");
      if (title) title.textContent = player.attributes.media_title || this.t("nothing_playing");
      const volume = root.querySelector("input[data-volume]");
      if (volume && !this.dragging.has("volume") && player.attributes.volume_level != null) {
        volume.value = Math.round(player.attributes.volume_level * 100);
        this.paintSlider(volume);
      }
      const id = player.attributes.media_content_id;
      if (id !== this.art.id) this.loadArt(id);
      const key = `${id}|${player.state}`;
      if (key !== this.libraryKey) this.renderLibrary();
    }
  }

  /** Whether any of this toy's entities changed between two hass objects. */
  touched(previous, next) {
    if (!this.map || !previous) return true;
    return Object.values(this.map.entities || {}).some((id) => previous.states[id] !== next.states[id]);
  }

  async loadArt(id) {
    this.art = { id, pattern: null };
    this.drawArt();
    if (!id || !this.library().some((item) => item.id === id)) return;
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
      svg.innerHTML = `<path class="idle-wave" d="M0 60 C 75 20, 150 20, 225 60 S 375 100, 450 60 S 560 25, 600 60"/>`;
      return;
    }
    const tracks = Object.entries(pattern.tracks);
    const end = Math.max(...tracks.map(([, frames]) => frames[frames.length - 1][0]), 1);
    const toyKinds = new Set((this.map?.outputs || []).map((o) => this.outputTrack(o)));
    svg.innerHTML =
      tracks
        .sort(([a], [b]) => Number(toyKinds.has(a)) - Number(toyKinds.has(b)))
        .map(([track, frames]) => {
          const list = frames.map(([t, v, i]) => ({ t, v, i: i || "linear" }));
          const signed = kindOf(track) === "rotate";
          let d = "";
          for (let x = 0; x <= 600; x += 3) {
            const v = sample(list, (x / 600) * end);
            const y = signed ? 60 - v * 50 : 112 - v * 104;
            d += `${x ? "L" : "M"}${x} ${y.toFixed(1)} `;
          }
          // the toy's own tracks in front, the rest faint
          return `<path class="art-curve" stroke="${trackColor(track)}" style="opacity:${toyKinds.has(track) ? 0.95 : 0.18}" d="${d}"/>`;
        })
        .join("") + `<line class="playhead" x1="-5" y1="0" x2="-5" y2="120"/>`;
    this.art.end = end;
  }

  tick() {
    cancelAnimationFrame(this.raf);
    const step = () => {
      if (!this.container?.isConnected || this.mode !== "patterns") return;
      const player = this.st(this.ent("pattern_player"));
      const attrs = player?.attributes || {};
      let position = Number(attrs.media_position);
      if (player?.state === "playing" && attrs.media_position_updated_at) {
        position += (Date.now() - new Date(attrs.media_position_updated_at).getTime()) / 1000;
      }
      const length = Number(attrs.media_duration);
      const root = this.container;
      const pos = root.querySelector("[data-pos]");
      if (pos) {
        const known = Number.isFinite(position) && player?.state !== "idle";
        const inCycle = known && length ? position % length : position;
        pos.textContent = known ? fmt(inCycle) : "0:00";
        root.querySelector("[data-dur]").textContent = length ? fmt(length) : "–:––";
        root.querySelector(".progress .bar i").style.width = known && length ? `${(inCycle / length) * 100}%` : "0";
        const head = root.querySelector(".now-art .playhead");
        if (head) {
          const x = known && length ? (inCycle / length) * 600 : -5;
          head.setAttribute("x1", x);
          head.setAttribute("x2", x);
        }
      }
      this.raf = requestAnimationFrame(step);
    };
    this.raf = requestAnimationFrame(step);
  }

  destroy() {
    cancelAnimationFrame(this.raf);
    clearInterval(this.timerClock);
    this.container = null;
  }
}

