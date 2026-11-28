// Live recording: one column per output of the toy (vibration, a second
// motor, rotation, air...). Slide a finger up and down a column to set that
// channel's power, feel it on the toy and get every channel back as its own
// pattern track (any length up to 2 hours). Several fingers can play several
// columns at once.

import { escapeHtml, framesFromValues, isSigned, MAX_DURATION_MS, trackColor } from "./studio-model.js";

const TICK_MS = 100;

export const RECORDER_STYLE = `
.recorder { display: grid; gap: 12px; }
.recorder .rec-head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.recorder .rec-head strong { flex: 1; font-size: 16px; font-weight: 500; }
.recorder .cols { display: grid; grid-template-columns: repeat(var(--cols, 1), minmax(0, 1fr)); gap: 12px; height: var(--pad-height, 300px); }
.recorder .col { position: relative; border-radius: 22px; overflow: hidden; touch-action: none; user-select: none; -webkit-user-select: none; cursor: ns-resize; background: linear-gradient(to top, color-mix(in srgb, var(--c) 6%, transparent), color-mix(in srgb, var(--c) 20%, transparent)), var(--secondary-background-color); border: 1px solid var(--divider-color); transition: box-shadow .3s, transform .2s var(--ease); }
.recorder .col.active { box-shadow: 0 0 0 2px var(--c), 0 8px 28px color-mix(in srgb, var(--c) 35%, transparent); transform: translateY(-1px); }
.recorder .col-fill { position: absolute; left: 0; right: 0; bottom: 0; height: 0; background: linear-gradient(to top, var(--c), color-mix(in srgb, var(--c) 55%, transparent)); opacity: .5; transition: height .08s linear, bottom .08s linear; }
.recorder .col.signed .col-fill { bottom: 50%; }
.recorder .col-mid { position: absolute; left: 8%; right: 8%; top: 50%; border-top: 2px dashed color-mix(in srgb, var(--c) 45%, transparent); display: none; }
.recorder .col.signed .col-mid { display: block; }
.recorder .col-label { position: absolute; top: 12px; left: 0; right: 0; text-align: center; font-size: 13px; font-weight: 500; pointer-events: none; }
.recorder .col-value { position: absolute; bottom: 12px; left: 0; right: 0; text-align: center; font-size: 22px; font-weight: 600; font-variant-numeric: tabular-nums; pointer-events: none; }
.recorder .col-value small { display: block; font-size: 11px; font-weight: 400; color: var(--secondary-text-color); }
.recorder .col-dot { position: absolute; left: 50%; width: 34px; height: 34px; margin: -17px 0 0 -17px; border-radius: 50%; background: var(--c); color: var(--c); border: 3px solid var(--card-background-color); box-shadow: 0 2px 10px rgba(0, 0, 0, .25); display: none; pointer-events: none; }
.recorder .col-dot::after { content: ""; position: absolute; inset: -3px; border-radius: 50%; border: 2px solid currentColor; opacity: 0; animation: ripple 1.4s ease-out infinite; }
.recorder .col.active .col-dot, .recorder .col.held .col-dot { display: block; }
.recorder.recording .col { animation: breathe 4s ease-in-out infinite; background-size: 100% 200%; }
.recorder .rec-time { font-variant-numeric: tabular-nums; font-size: 18px; }
.recorder.recording .rec-time { color: #E24B4A; }
.recorder .rec-dot { display: inline-block; width: 10px; height: 10px; border-radius: 50%; background: #E24B4A; margin-right: 6px; }
.recorder.recording .rec-dot { animation: blink 1s steps(2) infinite; }
.recorder .rec-foot { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; }
.recorder .rec-foot .grow { flex: 1; }
button.record { background: #E24B4A; color: white; border-color: #E24B4A; border-radius: 999px; padding: 0 20px; height: 44px; box-shadow: 0 4px 16px rgba(226, 75, 74, .35); }
button.record:hover:not(:disabled) { background: #c93b3a; border-color: #c93b3a; }
@keyframes blink { 50% { opacity: .2; } }
@keyframes breathe { 50% { background-position: 0 100%; } }
@keyframes ripple { from { opacity: .7; transform: scale(1); } to { opacity: 0; transform: scale(2.4); } }
@media (max-width: 640px) { .recorder .cols { --pad-height: 40vh; gap: 8px; } .recorder .rec-foot { gap: 8px 14px; } .recorder .rec-foot .grow { display: none; } .recorder button.record { width: 100%; } }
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
    this.timer = setInterval(() => this._tick(), TICK_MS);
    this._render();
  }

  get _t() {
    return this.options.t;
  }

  _render() {
    const t = this._t;
    const columns = this.channels
      .map(
        (channel) => `<div class="col ${isSigned(channel.track) ? "signed" : ""}" data-track="${escapeHtml(channel.track)}" style="--c:${trackColor(channel.track)}">
          <div class="col-mid"></div><div class="col-fill"></div><div class="col-dot"></div>
          <div class="col-label">${escapeHtml(channel.label)}</div>
          <div class="col-value">0%</div>
        </div>`
      )
      .join("");
    this.container.innerHTML = `
      <div class="card recorder">
        <div class="rec-head">
          <strong>${escapeHtml(t("record_title"))}</strong>
          <span class="rec-time"><span class="rec-dot"></span>00:00</span>
          <button class="small rec-close">${escapeHtml(t("close"))}</button>
        </div>
        <div class="hint" style="margin:0">${escapeHtml(t(this.channels.length > 1 ? "record_channels_hint" : "record_hint"))}</div>
        <div class="cols" style="--cols:${this.channels.length}">${columns}</div>
        <div class="rec-foot">
          <label class="check"><input type="checkbox" class="rec-toy" checked>${escapeHtml(t("record_on_toy"))}</label>
          <label class="check"><input type="checkbox" class="rec-hold">${escapeHtml(t("record_hold"))}</label>
          <span class="grow"></span>
          <button class="rec-toggle record">● ${escapeHtml(t("record_start"))}</button>
        </div>
      </div>`;
    const card = this.container.querySelector(".recorder");
    this.card = card;
    card.querySelector(".rec-toggle").addEventListener("click", () => (this.recording ? this.finish() : this.start()));
    card.querySelector(".rec-close").addEventListener("click", () => this.close());
    card.querySelector(".rec-hold").addEventListener("change", (event) => {
      if (event.target.checked) return;
      // letting go of "hold" releases every column nobody is touching
      const touched = new Set(this.pointers.values());
      for (const channel of this.channels) if (!touched.has(channel.track)) this._set(channel.track, 0, false);
    });
    card.querySelectorAll(".col").forEach((column) => {
      const track = column.dataset.track;
      const update = (event) => {
        const rect = column.getBoundingClientRect();
        const y = Math.min(1, Math.max(0, (event.clientY - rect.top) / rect.height));
        const value = isSigned(track) ? 1 - 2 * y : 1 - y;
        this._set(track, Math.round(value * 100) / 100, true);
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
        if (!card.querySelector(".rec-hold").checked) this._set(track, 0, false);
        else column.classList.toggle("held", this.values[track] !== 0);
      };
      column.addEventListener("pointerup", release);
      column.addEventListener("pointercancel", release);
    });
  }

  _set(track, value, touching) {
    this.values[track] = value;
    const column = [...this.card.querySelectorAll(".col")].find((c) => c.dataset.track === track);
    if (!column) return;
    const signed = isSigned(track);
    const fill = column.querySelector(".col-fill");
    const dot = column.querySelector(".col-dot");
    if (signed) {
      // fill from the middle: up is one direction, down the other
      fill.style.height = `${Math.abs(value) * 50}%`;
      fill.style.bottom = value >= 0 ? "50%" : `${50 - Math.abs(value) * 50}%`;
      dot.style.top = `${(1 - value) * 50}%`;
    } else {
      fill.style.height = `${value * 100}%`;
      dot.style.top = `${(1 - value) * 100}%`;
    }
    if (!touching && !value) column.classList.remove("held");
    const t = this._t;
    const direction = signed && value ? `<small>${escapeHtml(t(value < 0 ? "direction_left" : "direction_right"))}</small>` : "";
    column.querySelector(".col-value").innerHTML = `${Math.round(Math.abs(value) * 100)}%${direction}`;
  }

  start() {
    this.samples = Object.fromEntries(this.channels.map((c) => [c.track, []]));
    this.startedAt = performance.now();
    this.recording = true;
    this.card.classList.add("recording");
    this.card.querySelector(".rec-toggle").textContent = `■ ${this._t("record_stop")}`;
  }

  finish() {
    if (!this.recording) return;
    this.recording = false;
    this.card.classList.remove("recording");
    this.card.querySelector(".rec-toggle").textContent = `● ${this._t("record_start")}`;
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
    this.finish();
    clearInterval(this.timer);
    this.timer = null;
    this._stopToy();
    this.container.innerHTML = "";
    this.options.onClose?.();
  }

  _tick() {
    if (this.recording) {
      for (const channel of this.channels) this.samples[channel.track].push(this.values[channel.track]);
      const elapsed = performance.now() - this.startedAt;
      this.card.querySelector(".rec-time").innerHTML = `<span class="rec-dot"></span>${formatTime(elapsed)}`;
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
