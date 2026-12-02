// Dashboard card: the studio's Simple or Patterns screen for one toy.
//
//   type: custom:lovense-toy-card
//   device_id: <a toy's device>   # optional: the first toy otherwise
//   mode: simple                  # or: patterns
//
// Loaded on every dashboard by the integration (frontend.add_extra_js_url);
// it reuses studio-control.js, so the card and Pattern Studio look and act
// the same.

import { CATEGORY_COLORS, DOMAIN, escapeHtml } from "./studio-model.js";
import { translator } from "./studio-strings.js";
import { SELECT_STYLE } from "./studio-select.js";
import { CONTROL_STYLE, ToyControl } from "./studio-control.js";
import { DIALOG_STYLE, POWER_ICON, powerOff, toast } from "./studio-dialogs.js";
import { applyTheme } from "./studio-theme.js";

const CARD = "lovense-toy-card";

const STYLE = `
:host { display: block; color: var(--primary-text-color); --primary-color: var(--accent-a); --ease: cubic-bezier(.2, .8, .2, 1); --spring: cubic-bezier(.34, 1.56, .64, 1); --soft-shadow: 0 1px 2px rgba(0, 0, 0, .05), 0 6px 20px rgba(0, 0, 0, .06); --radius-small: 12px; --accent-a: ${CATEGORY_COLORS.user}; --accent-b: #D4537E; }
* { box-sizing: border-box; }
ha-card { overflow: hidden; }
.head { display: flex; align-items: center; gap: 10px; padding: 16px 16px 0; }
.head .name { flex: 1; min-width: 0; font-size: 18px; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pill { display: inline-flex; align-items: center; gap: 6px; height: 28px; padding: 0 10px; border-radius: 999px; background: var(--secondary-background-color); font-size: 12px; color: var(--secondary-text-color); white-space: nowrap; }
.pill .led { width: 8px; height: 8px; border-radius: 50%; background: #9e9e9e; }
.pill.on .led { background: #5BD08A; }
.stop { height: 30px; padding: 0 12px; border-radius: 999px; border: none; background: #E24B4A; color: white; font: inherit; font-size: 13px; cursor: pointer; }
.stop:active { transform: scale(.96); }
.power { width: 30px; height: 30px; padding: 0; border-radius: 50%; border: 1px solid var(--divider-color); background: transparent; color: var(--secondary-text-color); display: inline-flex; align-items: center; justify-content: center; cursor: pointer; }
.power:hover { color: #E24B4A; border-color: #E24B4A; }
.power svg { pointer-events: none; }
.body { padding: 12px 16px 16px; }
.note { color: var(--secondary-text-color); padding: 8px 0; }
input, button, .sel-button { font: inherit; color: var(--primary-text-color); background: var(--card-background-color); border: 1px solid var(--divider-color); border-radius: var(--radius-small); height: 36px; padding: 0 12px; transition: border-color .15s, background-color .15s, transform .1s; }
button { cursor: pointer; white-space: nowrap; }
button:hover:not(:disabled), .sel-button:hover:not(:disabled) { border-color: var(--primary-color); }
button:active:not(:disabled) { transform: scale(.96); }
.small { height: 32px; padding: 0 10px; font-size: 13px; }
.dot { width: 8px; height: 8px; border-radius: 50%; flex: none; }
.search { width: 100%; border-radius: 999px; padding: 0 16px; }
@keyframes rise { from { opacity: 0; transform: translateY(6px); } }
@keyframes pop { from { opacity: 0; transform: scale(.94); } }
@keyframes flow { to { stroke-dashoffset: -490; } }
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { animation: none !important; transition: none !important; } }
${SELECT_STYLE}
${DIALOG_STYLE}
${CONTROL_STYLE}
:host(.calm) *, :host(.calm) *::before, :host(.calm) *::after { animation: none !important; transition: none !important; }
/* inside a card the studio's cards become plain sections (after CONTROL_STYLE: these win) */
.ctl { gap: 0; }
.ctl .card { border: none; box-shadow: none; padding: 14px 0; background: transparent; border-radius: 0; animation: none; }
.ctl > .card + .card, .ctl > .ctl-grid + .card, .ctl-grid > .card + .card { border-top: 1px solid var(--divider-color); }
.ctl .hero { flex-wrap: wrap; gap: 12px; padding: 14px; margin-bottom: 6px; border-radius: 18px; background: linear-gradient(135deg, color-mix(in srgb, var(--accent-a) 18%, var(--card-background-color)), color-mix(in srgb, var(--accent-b) 14%, var(--card-background-color))); }
.ctl .hero .name, .ctl .hero .sub { display: none; }
.ctl .hero-text { flex: 1 1 120px; display: flex; align-items: center; }
.ctl .hero .timer-slot { margin-top: 0 !important; }
.ctl .quick { display: grid; grid-template-columns: repeat(4, 1fr); flex-basis: 100%; margin: 0; }
.ctl .quick button { padding: 0 4px; }
.ctl .orb { width: 60px; height: 60px; }
.ctl .orb .orb-value { font-size: 16px; }
.ctl-grid, .ctl-grid.two { grid-template-columns: 1fr; gap: 0; }
.ctl .libcard { min-height: 0; }
/* the card is narrow: player, its settings, then the library */
.ctl-grid.two { display: contents; }
.ctl .card.now { order: 1; }
.ctl .card.settings { order: 2; border-top: 1px solid var(--divider-color); }
.ctl .card.libcard { order: 3; border-top: 1px solid var(--divider-color); }
.now-clear { top: 22px; right: 8px; }
.chan { gap: 6px; }
.slider-line, .slider-line:has(.lbl) { grid-template-columns: 116px minmax(0, 1fr) 44px; gap: 10px; }
.slider-line > span:first-child:not(.lbl) { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.chan-line { grid-template-columns: auto minmax(0, 1fr) 44px; }
.chan-line .chan-name { display: none; }
.now-art { height: 90px; }
.transport { gap: 8px; }
.lib { max-height: 260px; }
`;

class LovenseToyCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._t = translator(() => this._hass);
    this._library = [];
    this._control = null;
    // the colours chosen in Pattern Studio (this browser), applied once connected
    this._onTheme = () => applyTheme(this);
  }

  static getStubConfig() {
    return { mode: "simple" };
  }

  static getConfigForm() {
    return {
      schema: [
        { name: "device_id", selector: { device: { integration: DOMAIN } } },
        {
          name: "mode",
          default: "simple",
          selector: { select: { mode: "box", options: ["simple", "patterns"] } },
        },
      ],
      computeLabel: (schema) => ({ device_id: "Toy", mode: "Mode" })[schema.name],
      computeHelper: (schema) =>
        schema.name === "device_id" ? "Empty: the first Lovense or We-Vibe toy." : undefined,
    };
  }

  setConfig(config) {
    if (config.mode && !["simple", "patterns"].includes(config.mode)) {
      throw new Error("mode: simple or patterns");
    }
    const changed = JSON.stringify(config) !== JSON.stringify(this._config);
    this._config = { mode: "simple", ...config };
    if (changed && this._hass) this._load();
  }

  getCardSize() {
    return this._config?.mode === "patterns" ? 9 : 4;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  set hass(hass) {
    const previous = this._hass;
    this._hass = hass;
    if (!previous) {
      this._load();
      return;
    }
    if (this._control?.touched(previous, hass)) {
      this._control.update();
      this._renderHead();
    }
  }

  _ws(type, data = {}) {
    return this._hass.callWS({ type: `${DOMAIN}/${type}`, ...data });
  }

  _fail(err) {
    console.error("Lovense toy card:", err);
    this.dispatchEvent(
      new CustomEvent("hass-notification", { detail: { message: err?.message || String(err) }, bubbles: true, composed: true })
    );
  }

  async _load() {
    const request = (this._request = (this._request || 0) + 1);
    if (!this.shadowRoot.querySelector("ha-card")) {
      this.shadowRoot.innerHTML = `<style>${STYLE}</style><ha-card><div class="head"></div><div class="body"></div></ha-card>`;
      this.shadowRoot.querySelector(".head").addEventListener("click", (event) => {
        if (event.target.closest(".stop")) this._hass.callService(DOMAIN, "stop", { device_id: this._toy.device_id }).catch((err) => this._fail(err));
        const entity = this._control?.map?.entities?.power_off;
        if (event.target.closest(".power") && entity)
          powerOff(this.shadowRoot, this._t, this._hass, this._toy.name, entity).catch((err) => this._fail(err));
      });
    }
    let toys = [];
    try {
      toys = (await this._ws("toys")).toys;
      if (this._config.mode === "patterns") this._library = (await this._ws("patterns/list")).patterns;
    } catch (err) {
      this._fail(err);
    }
    if (request !== this._request) return;
    this._toy = toys.find((toy) => toy.device_id === this._config.device_id) || (this._config.device_id ? null : toys[0]) || null;
    this._control?.destroy();
    this._control = new ToyControl({
      t: this._t,
      ws: (type, data) => this._ws(type, data),
      hass: () => this._hass,
      toast: (message) => toast(this, message),
      dialogRoot: () => this.shadowRoot,
      onCreate: () => {
        history.pushState(null, "", "/pattern-studio");
        window.dispatchEvent(new CustomEvent("location-changed"));
      },
      onLibraryChanged: async () => {
        this._library = (await this._ws("patterns/list")).patterns;
        this._control?.renderLibrary();
      },
      fail: (err) => this._fail(err),
      library: () => this._library,
      // the card has no editor: the pencil opens the pattern in Pattern Studio
      onEdit: (id) => {
        history.pushState(null, "", `/pattern-studio?edit=${encodeURIComponent(id)}`);
        window.dispatchEvent(new CustomEvent("location-changed"));
      },
    });
    await this._control.setToy(this._toy);
    if (request !== this._request) return;
    this._renderHead();
    const body = this.shadowRoot.querySelector(".body");
    if (!this._toy) {
      body.innerHTML = `<div class="note">${escapeHtml(this._t("no_toys_hint"))}</div>`;
      return;
    }
    this._control.render(body, this._config.mode);
  }

  _renderHead() {
    const head = this.shadowRoot.querySelector(".head");
    if (!head) return;
    if (!this._toy) {
      head.innerHTML = `<span class="name">${escapeHtml(this._t("no_toys"))}</span>`;
      return;
    }
    const states = this._hass.states;
    const entities = this._control?.map?.entities || {};
    const connected = states[entities.connected]?.state === "on";
    const battery = Number(states[entities.battery]?.state);
    head.innerHTML = `
      <span class="name">${escapeHtml(this._toy.name)}</span>
      <span class="pill ${connected ? "on" : ""}" title="${escapeHtml(this._t(connected ? "connected" : "disconnected"))}"><span class="led"></span>${
        Number.isFinite(battery) ? `${Math.round(battery)}%` : escapeHtml(this._t(connected ? "connected" : "disconnected"))
      }</span>
      ${connected && entities.power_off ? `<button class="power" title="${escapeHtml(this._t("power_off_hint"))}" aria-label="${escapeHtml(this._t("power_off_hint"))}"><svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor"><path d="${POWER_ICON}"/></svg></button>` : ""}
      <button class="stop" title="${escapeHtml(this._t("stop"))}">■</button>`;
  }

  disconnectedCallback() {
    this._control?.destroy();
    window.removeEventListener("lovense-theme-changed", this._onTheme);
  }

  connectedCallback() {
    window.addEventListener("lovense-theme-changed", this._onTheme);
    applyTheme(this);
    // back on the dashboard: draw again (destroy() stopped the animations)
    if (this._hass && this._control && this._toy) {
      const body = this.shadowRoot.querySelector(".body");
      if (body) this._control.render(body, this._config.mode);
    }
  }
}

if (!customElements.get(CARD)) {
  customElements.define(CARD, LovenseToyCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: CARD,
    name: "Lovense & WeVibe toy",
    description: "Channels or the pattern player of one toy, as in Pattern Studio.",
    preview: false,
    documentationURL: "https://github.com/FLab-Projects/Lovense-WeVibe-Home-Assistant-integration#on-a-dashboard",
  });
}
