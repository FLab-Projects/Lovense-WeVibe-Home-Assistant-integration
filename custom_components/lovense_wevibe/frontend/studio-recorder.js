// Live recording: one capsule per output of the toy (vibration, a second
// motor, rotation, air...). Slide a finger up and down a capsule to set that
// channel's power, feel it on the toy and get every channel back as its own
// pattern track (any length up to 2 hours). Several fingers can play several
// capsules at once. A live graph above shows the last 20 seconds.

import { escapeHtml, framesFromValues, isSigned, MAX_DURATION_MS, trackColor } from "./studio-model.js";

const TICK_MS = 100;
const TRACE_SAMPLES = 200; // 20 seconds on the live graph

export const RECORDER_STYLE = `
.recorder { flex: 1; display: grid; grid-template-rows: auto auto minmax(0, 1fr) auto; gap: 16px; width: 100%; max-width: 980px; margin: 0 auto; animation: rise .35s var(--ease) both; }
.rec-screen { border-radius: 24px; background: var(--card-background-color); border: 1px solid var(--divider-color); box-shadow: var(--soft-shadow); padding: 12px 16px 8px; transition: box-shadow .3s, border-color .3s; }
.recorder.recording .rec-screen { border-color: color-mix(in srgb, #E24B4A 55%, var(--divider-color)); box-shadow: 0 0 0 3px color-mix(in srgb, #E24B4A 14%, transparent), var(--soft-shadow); }
.rec-status { display: flex; align-items: center; justify-content: space-between; gap: 10px; font-size: 12px; color: var(--secondary-text-color); }
.rec-time { display: inline-flex; align-items: center; gap: 8px; font-size: 22px; font-weight: 600; font-variant-numeric: tabular-nums; color: var(--primary-text-color); }
.recorder.recording .rec-time { color: #E24B4A; }
.rec-dot { width: 10px; height: 10px; border-radius: 50%; background: var(--divider-color); }
.recorder.recording .rec-dot { background: #E24B4A; animation: blink 1s steps(2) infinite; }
.rec-graph { display: block; width: 100%; height: 110px; margin-top: 6px; overflow: visible; }
.rec-graph .trace { fill: none; stroke-width: 2.5; stroke-linejoin: round; stroke-linecap: round; vector-effect: non-scaling-stroke; }
.rec-graph .trace-fill { opacity: .12; }
.rec-graph .base { stroke: var(--divider-color); stroke-width: 1; stroke-dasharray: 3 5; vector-effect: non-scaling-stroke; }
.rec-hint { text-align: center; font-size: 13px; color: var(--secondary-text-color); line-height: 1.5; margin: 0 12px; }
.rec-pads { display: flex; justify-content: center; gap: clamp(16px, 5vw, 44px); min-height: 0; }
.rec-pad { display: grid; grid-template-rows: minmax(0, 1fr) auto auto; justify-items: center; gap: 6px; min-height: 0; }
.rec-pad .pad-label { font-size: 13px; font-weight: 500; }
.rec-pad .pad-value { font-size: 17px; font-weight: 600; font-variant-numeric: tabular-nums; min-height: 36px; line-height: 1.2; text-align: center; }
.rec-pad .pad-value small { display: block; font-size: 11px; font-weight: 400; color: var(--secondary-text-color); }
.cap-slider { position: relative; width: clamp(76px, 16vw, 100px); height: 100%; min-height: 160px; border-radius: 999px; overflow: hidden; touch-action: none; user-select: none; -webkit-user-select: none; cursor: ns-resize; background: color-mix(in srgb, var(--c) 10%, var(--secondary-background-color)); box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--c) 22%, var(--divider-color)); transition: box-shadow .25s, transform .3s var(--spring); }
.cap-slider.active { box-shadow: inset 0 0 0 2px var(--c), 0 10px 30px color-mix(in srgb, var(--c) 35%, transparent); transform: scale(1.03); }
.cap-fill { position: absolute; left: 0; right: 0; bottom: 0; height: 0; background: linear-gradient(to top, var(--c), color-mix(in srgb, var(--c) 65%, white)); transition: height .08s linear, bottom .08s linear; }
.cap-slider.signed .cap-fill { bottom: 50%; }
.cap-mid { display: none; position: absolute; left: 20%; right: 20%; top: 50%; border-top: 2px dashed color-mix(in srgb, var(--c) 55%, transparent); }
.cap-slider.signed .cap-mid { display: block; }
.cap-grip { position: absolute; left: 50%; bottom: 14px; width: 28px; height: 4px; margin-left: -14px; border-radius: 2px; background: color-mix(in srgb, var(--c) 40%, transparent); pointer-events: none; }
.cap-slider.signed .cap-grip { display: none; }
.rec-foot { display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; gap: 12px 20px; }
.rec-opt { display: inline-flex; align-items: center; gap: 10px; padding: 8px 16px 8px 10px; border-radius: 999px; background: var(--card-background-color); border: 1px solid var(--divider-color); cursor: pointer; max-width: 100%; }
.rec-opt span { display: grid; line-height: 1.25; }
.rec-opt small { font-size: 11px; color: var(--secondary-text-color); }
.rec-foot .rec-opt:first-child { justify-self: end; }
.rec-foot .rec-opt:last-child { justify-self: start; }
.rec-center { display: grid; justify-items: center; gap: 6px; font-size: 13px; font-weight: 500; }
button.rec-button { width: 76px; height: 76px; padding: 0; border-radius: 50%; border: 4px solid color-mix(in srgb, #E24B4A 30%, var(--card-background-color)); background: var(--card-background-color); display: inline-flex; align-items: center; justify-content: center; box-shadow: 0 6px 20px rgba(226, 75, 74, .3); }
button.rec-button:hover:not(:disabled) { background: var(--card-background-color); border-color: color-mix(in srgb, #E24B4A 55%, var(--card-background-color)); }
button.rec-button i { width: 54px; height: 54px; border-radius: 50%; background: #E24B4A; transition: width .3s var(--spring), height .3s var(--spring), border-radius .3s var(--spring); }
.recorder.recording button.rec-button i { width: 28px; height: 28px; border-radius: 8px; }
@keyframes blink { 50% { opacity: .2; } }
@media (max-width: 640px) {
  .recorder { gap: 12px; }
  .rec-graph { height: 80px; }
  .cap-slider { min-height: 200px; }
  .rec-foot { grid-template-columns: 1fr 1fr; }
  .rec-center { grid-column: 1 / -1; grid-row: 1; }
  .rec-foot .rec-opt:first-child, .rec-foot .rec-opt:last-child { justify-self: stretch; padding-right: 10px; border-radius: 22px; font-size: 13px; }
}
@media (max-height: 500px) and (orientation: landscape) { .cap-slider { min-height: 120px; } .rec-graph { height: 60px; } .rec-hint { display: none; } }
`;

function formatTime(ms) {
  const total = Math.floor(ms / 1000);
  const hours = Math.floor(total / 3600);
  const minutes = String(Math.floor((total % 3600) / 60)).padStart(2, "0");
  const seconds = String(total % 60).padStart(2, "0");
  return hours ? `${hours}:${minutes}:${seconds}` : `${minutes}:${seconds}`;
}

export class Recorder {
  /**
   * options: { t, ws(type, data) -> Promise, deviceId() -> id | null,
   *            channels() -> [{track, label}] (the toy's outputs; one column each),
   *            onDone({tracks, durationMs} | null), onError(err), onClose() }
   */
  constructor(container, options) {
    this.container = container;
    this.options = options;
    this.channels = options.channels();
    if (!this.channels.length) this.channels = [{ track: "vibrate", label: options.t("track_vibrate") }];
    this.values = Object.fromEntries(this.channels.map((c) => [c.track, 0]));
    this.pointers = new Map(); // pointerId -> track
    this.recording = false;
    this.samples = {};
    this.startedAt = 0;
    this.lastSent = null;
    this.closed = false;
    this.trace = Object.fromEntries(this.channels.map((c) => [c.track, []]));
    this.timer = setInterval(() => this._tick(), TICK_MS);
    this._render();
  }

  get _t() {
    return this.options.t;
  }

  _render() {
    const t = this._t;
    const pads = this.channels
      .map(
        (channel) => `<div class="rec-pad" style="--c:${trackColor(channel.track)}">
          <div class="cap-slider ${isSigned(channel.track) ? "signed" : ""}" data-track="${escapeHtml(channel.track)}" role="slider" aria-label="${escapeHtml(channel.label)}" aria-valuemin="${isSigned(channel.track) ? -100 : 0}" aria-valuemax="100" aria-valuenow="0">
            <div class="cap-mid"></div><div class="cap-fill"></div><div class="cap-grip"></div>
          </div>
          <div class="pad-label">${escapeHtml(channel.label)}</div>
          <div class="pad-value">0%</div>
        </div>`
      )
      .join("");
    const option = (cls, label, hint, checked) =>
      `<label class="rec-opt"><input type="checkbox" class="${cls}" ${checked ? "checked" : ""}><span>${escapeHtml(label)}<small>${escapeHtml(hint)}</small></span></label>`;
    this.container.innerHTML = `
      <div class="recorder">
        <div class="rec-screen">
          <div class="rec-status"><span class="rec-time"><span class="rec-dot"></span><span class="clock">00:00</span></span><span>${escapeHtml(t("record_graph"))}</span></div>
          <svg class="rec-graph" viewBox="0 0 ${TRACE_SAMPLES - 1} 100" preserveAspectRatio="none" aria-hidden="true"></svg>
        </div>
        <div class="rec-hint">${escapeHtml(t(this.channels.length > 1 ? "record_channels_hint" : "record_hint"))}</div>
        <div class="rec-pads">${pads}</div>
        <div class="rec-foot">
          ${option("rec-toy", t("record_on_toy"), t("record_on_toy_hint"), true)}
          <div class="rec-center">
            <button class="rec-button" aria-label="${escapeHtml(t("record_start"))}"><i></i></button>
            <span class="rec-label">${escapeHtml(t("record_start"))}</span>
          </div>
          ${option("rec-hold", t("record_hold"), t("record_hold_hint"), false)}
        </div>
      </div>`;
    const card = this.container.querySelector(".recorder");
    this.card = card;
    this.graph = card.querySelector(".rec-graph");
    card.querySelector(".rec-button").addEventListener("click", () => (this.recording ? this.finish() : this.start()));
    card.querySelector(".rec-hold").addEventListener("change", (event) => {
      if (event.target.checked) return;
      // letting go of "hold" releases every capsule nobody is touching
      const touched = new Set(this.pointers.values());
      for (const channel of this.channels) if (!touched.has(channel.track)) this._set(channel.track, 0);
    });
    card.querySelectorAll(".cap-slider").forEach((column) => {
      const track = column.dataset.track;
      const update = (event) => {
        const rect = column.getBoundingClientRect();
        const y = Math.min(1, Math.max(0, (event.clientY - rect.top) / rect.height));
        const value = isSigned(track) ? 1 - 2 * y : 1 - y;
        this._set(track, Math.round(value * 100) / 100);
      };
      column.addEventListener("pointerdown", (event) => {
        event.preventDefault();
        column.setPointerCapture(event.pointerId);
        this.pointers.set(event.pointerId, track);
        column.classList.add("active");
        update(event);
      });
      column.addEventListener("pointermove", (event) => {
        if (this.pointers.get(event.pointerId) === track) update(event);
      });
      const release = (event) => {
        if (this.pointers.get(event.pointerId) !== track) return;
        this.pointers.delete(event.pointerId);
        if ([...this.pointers.values()].includes(track)) return;
        column.classList.remove("active");
        if (!card.querySelector(".rec-hold").checked) this._set(track, 0);
      };
      column.addEventListener("pointerup", release);
      column.addEventListener("pointercancel", release);
    });
    this._drawTrace();
  }

  /** The live graph: the last 20 seconds of every channel. */
  _drawTrace() {
    if (!this.graph) return;
    const y = (track, value) => (isSigned(track) ? 50 - value * 46 : 96 - value * 92);
    let body = `<line class="base" x1="0" y1="96" x2="${TRACE_SAMPLES - 1}" y2="96"/>`;
    for (const channel of this.channels) {
      const values = this.trace[channel.track];
      const offset = TRACE_SAMPLES - values.length;
      const color = trackColor(channel.track);
      const line = values.map((value, i) => `${i ? "L" : "M"}${offset + i} ${y(channel.track, value).toFixed(1)}`).join(" ");
      if (!line) continue;
      if (!isSigned(channel.track)) body += `<path class="trace-fill" fill="${color}" d="${line} L${TRACE_SAMPLES - 1} 96 L${offset} 96 Z"/>`;
      body += `<path class="trace" stroke="${color}" d="${line}"/>`;
    }
    this.graph.innerHTML = body;
  }

  _set(track, value) {
    this.values[track] = value;
    const column = [...this.card.querySelectorAll(".cap-slider")].find((c) => c.dataset.track === track);
    if (!column) return;
    const signed = isSigned(track);
    const fill = column.querySelector(".cap-fill");
    if (signed) {
      // fill from the middle: up is one direction, down the other
      fill.style.height = `${Math.abs(value) * 50}%`;
      fill.style.bottom = value >= 0 ? "50%" : `${50 - Math.abs(value) * 50}%`;
    } else {
      fill.style.height = `${value * 100}%`;
    }
    column.setAttribute("aria-valuenow", String(Math.round(value * 100)));
    const t = this._t;
    const direction = signed && value ? `<small>${escapeHtml(t(value < 0 ? "direction_left" : "direction_right"))}</small>` : "";
    column.parentElement.querySelector(".pad-value").innerHTML = `${Math.round(Math.abs(value) * 100)}%${direction}`;
  }

  _renderButton() {
    const label = this._t(this.recording ? "record_stop" : "record_start");
    this.card.querySelector(".rec-label").textContent = label;
    this.card.querySelector(".rec-button").setAttribute("aria-label", label);
  }

  start() {
    this.samples = Object.fromEntries(this.channels.map((c) => [c.track, []]));
    this.startedAt = performance.now();
    this.recording = true;
    this.card.classList.add("recording");
    this.card.querySelector(".clock").textContent = "00:00";
    this._renderButton();
  }

  finish() {
    if (!this.recording) return;
    this.recording = false;
    this.card.classList.remove("recording");
    this._renderButton();
    const tracks = {};
    let length = 0;
    for (const [track, values] of Object.entries(this.samples)) {
      length = Math.max(length, values.length);
      if (values.length > 1 && values.some((value) => value !== 0)) tracks[track] = framesFromValues(values, TICK_MS);
    }
    if (!Object.keys(tracks).length) {
      this.options.onDone(null);
      return;
    }
    this.options.onDone({ tracks, durationMs: (length - 1) * TICK_MS });
  }

  close() {
    if (this.closed) return;
    this.closed = true;
    this.finish();
    clearInterval(this.timer);
    this.timer = null;
    this._stopToy();
    this.container.innerHTML = "";
    this.options.onClose?.();
  }

  _tick() {
    for (const channel of this.channels) {
      const trace = this.trace[channel.track];
      trace.push(this.values[channel.track]);
      if (trace.length > TRACE_SAMPLES) trace.shift();
    }
    this._drawTrace();
    if (this.recording) {
      for (const channel of this.channels) this.samples[channel.track].push(this.values[channel.track]);
      const elapsed = performance.now() - this.startedAt;
      this.card.querySelector(".clock").textContent = formatTime(elapsed);
      if (elapsed >= MAX_DURATION_MS) {
        this.finish();
        this.options.onError(new Error(this._t("record_limit")));
      }
    }
    this._sendLive();
  }

  _sendLive() {
    const deviceId = this.options.deviceId();
    const onToy = this.card?.querySelector(".rec-toy")?.checked;
    if (!deviceId || !onToy) return;
    const values = { ...this.values };
    const key = JSON.stringify(values);
    const active = this.pointers.size > 0 || Object.values(values).some((v) => v !== 0) || this.recording;
    // idle at zero: say it once, then let the server watchdog rest
    if (!active && this.lastSent === key) return;
    this.lastSent = key;
    this.options.ws("patterns/live", { device_id: deviceId, values }).catch((err) => {
      this.card.querySelector(".rec-toy").checked = false;
      this.options.onError(err);
    });
  }

  _stopToy() {
    const deviceId = this.options.deviceId();
    if (deviceId) this.options.ws("patterns/preview_stop", { device_id: deviceId }).catch(() => {});
  }
}
