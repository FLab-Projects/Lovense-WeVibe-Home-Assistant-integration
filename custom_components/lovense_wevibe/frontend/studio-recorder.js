// Live recording: move a finger or the mouse on a pad, feel it on the toy,
// and get the movement back as pattern tracks (any length up to 2 hours).

import { escapeHtml, framesFromValues, MAX_DURATION_MS, TRACK_COLORS } from "./studio-model.js";

const TICK_MS = 100;

export const RECORDER_STYLE = `
.recorder .pad { position: relative; height: 220px; border-radius: 20px; background: linear-gradient(to top, rgba(127, 119, 221, .05), rgba(127, 119, 221, .22)), var(--secondary-background-color); background-size: 100% 200%; transition: box-shadow .3s; touch-action: none; user-select: none; cursor: ns-resize; overflow: hidden; border: 1px solid var(--divider-color); }
.recorder .pad-level { position: absolute; left: 0; right: 0; bottom: 0; height: 0; opacity: .35; border-radius: 16px 16px 0 0; transition: height .08s linear; }
.recorder.recording .pad { animation: breathe 4s ease-in-out infinite; box-shadow: inset 0 0 0 2px rgba(226, 75, 74, .35); }
.recorder .pad-dot::after { content: ""; position: absolute; inset: -3px; border-radius: 50%; border: 2px solid currentColor; opacity: 0; animation: ripple 1.4s ease-out infinite; }
.recorder .pad-dot { position: absolute; width: 28px; height: 28px; margin: -14px 0 0 -14px; border-radius: 50%; border: 3px solid var(--card-background-color); display: none; }
.recorder .pad-mid { position: absolute; top: 0; bottom: 0; left: 50%; border-left: 1px dashed var(--divider-color); display: none; }
.recorder .rec-time { font-variant-numeric: tabular-nums; font-size: 18px; }
.recorder.recording .rec-time { color: #E24B4A; }
.recorder .rec-dot { display: inline-block; width: 10px; height: 10px; border-radius: 50%; background: #E24B4A; margin-right: 6px; }
.recorder.recording .rec-dot { animation: blink 1s steps(2) infinite; }
button.record { background: #E24B4A; color: white; border-color: #E24B4A; }
@keyframes blink { 50% { opacity: .2; } }
@keyframes breathe { 50% { background-position: 0 100%; } }
@keyframes ripple { from { opacity: .7; transform: scale(1); } to { opacity: 0; transform: scale(2.4); } }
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
   *            secondKind() -> second output kind | null, onDone({tracks, durationMs}), onError(err), onClose() }
   */
  constructor(container, options) {
    this.container = container;
    this.options = options;
    this.value = 0;
    this.rotation = 0;
    this.pressed = false;
    this.recording = false;
    this.samples = { vibrate: [], second: [] };
    this.secondKind = null;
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
    // left-right drives the toy's second output: rotation (signed, centre
    // = still), constriction or thrusting (0 at the left edge)
    const second = this.options.secondKind();
    this.secondKind = second;
    this.container.innerHTML = `
      <div class="card recorder">
        <div class="row">
          <strong class="grow">${escapeHtml(t("record_title"))}</strong>
          <span class="rec-time"><span class="rec-dot"></span>00:00</span>
          <button class="small rec-close">${escapeHtml(t("close"))}</button>
        </div>
        <p class="hint" style="margin-top:0">${escapeHtml(t("record_hint"))}</p>
        <div class="pad"><div class="pad-mid"></div><div class="pad-level"></div><div class="pad-dot"></div></div>
        <div class="row" style="margin-top:12px">
          <label class="check"><input type="checkbox" class="rec-toy" checked>${escapeHtml(t("record_on_toy"))}</label>
          <label class="check"><input type="checkbox" class="rec-hold">${escapeHtml(t("record_hold"))}</label>
          ${second ? `<label class="check"><input type="checkbox" class="rec-rotate">${escapeHtml(t("record_second", { track: t(`track_${second}`).toLowerCase() }))}</label>` : ""}
          <span class="grow"></span>
          <button class="rec-toggle record">● ${escapeHtml(t("record_start"))}</button>
        </div>
      </div>`;
    const card = this.container.querySelector(".recorder");
    this.card = card;
    this.pad = card.querySelector(".pad");
    this.level = card.querySelector(".pad-level");
    this.dot = card.querySelector(".pad-dot");
    this.level.style.background = TRACK_COLORS.vibrate;
    this.dot.style.background = TRACK_COLORS.vibrate;
    this.dot.style.color = TRACK_COLORS.vibrate;
    card.querySelector(".rec-toggle").addEventListener("click", () =>
      this.recording ? this.finish() : this.start()
    );
    card.querySelector(".rec-close").addEventListener("click", () => this.close());
    card.querySelector(".rec-rotate")?.addEventListener("change", (event) => {
      card.querySelector(".pad-mid").style.display = event.target.checked && second === "rotate" ? "block" : "none";
    });
    const update = (event) => {
      const rect = this.pad.getBoundingClientRect();
      const x = Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width));
      const y = Math.min(1, Math.max(0, (event.clientY - rect.top) / rect.height));
      this.value = Math.round((1 - y) * 100) / 100;
      const signed = this.secondKind === "rotate";
      this.rotation = this._rotateEnabled ? Math.round((signed ? x * 2 - 1 : x) * 100) / 100 : 0;
      this.dot.style.left = `${x * 100}%`;
      this.dot.style.top = `${y * 100}%`;
      this._draw();
    };
    this.pad.addEventListener("pointerdown", (event) => {
      this.pressed = true;
      this.pad.setPointerCapture(event.pointerId);
      this.dot.style.display = "block";
      update(event);
    });
    this.pad.addEventListener("pointermove", (event) => {
      if (this.pressed) update(event);
    });
    const release = () => {
      if (!this.pressed) return;
      this.pressed = false;
      if (!card.querySelector(".rec-hold").checked) {
        this.value = 0;
        this.rotation = 0;
        this.dot.style.display = "none";
      }
      this._draw();
    };
    this.pad.addEventListener("pointerup", release);
    this.pad.addEventListener("pointercancel", release);
  }

  get _rotateEnabled() {
    return !!this.card?.querySelector(".rec-rotate")?.checked;
  }

  _draw() {
    this.level.style.height = `${this.value * 100}%`;
  }

  start() {
    this.samples = { vibrate: [], second: [] };
    this.startedAt = performance.now();
    this.recording = true;
    this.card.classList.add("recording");
    const button = this.card.querySelector(".rec-toggle");
    button.textContent = `■ ${this._t("record_stop")}`;
  }

  finish() {
    if (!this.recording) return;
    this.recording = false;
    this.card.classList.remove("recording");
    this.card.querySelector(".rec-toggle").textContent = `● ${this._t("record_start")}`;
    const { vibrate, second } = this.samples;
    if (vibrate.length < 2 || !vibrate.some((value) => value > 0)) {
      this.options.onDone(null);
      return;
    }
    const tracks = { vibrate: framesFromValues(vibrate, TICK_MS) };
    if (this._rotateEnabled && this.secondKind && second.some((value) => value !== 0)) {
      tracks[this.secondKind] = framesFromValues(second, TICK_MS);
    }
    this.options.onDone({ tracks, durationMs: (vibrate.length - 1) * TICK_MS });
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
      this.samples.vibrate.push(this.value);
      this.samples.second.push(this.rotation);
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
    const values = { vibrate: this.value };
    if (this._rotateEnabled && this.secondKind) values[this.secondKind] = this.rotation;
    const key = JSON.stringify(values);
    const active = this.pressed || this.value > 0 || this.recording;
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
