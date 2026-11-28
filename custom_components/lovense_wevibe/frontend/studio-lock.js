// PIN lock of the studio: a soft curtain over the panel for a shared tablet.
// The PIN is checked by Home Assistant (lovense_wevibe/studio/unlock); the
// panel locks itself after a while without touches. "Stop all" stays usable.

import { escapeHtml } from "./studio-model.js";

const ACTIVE_KEY = "lovense_wevibe.studio.active";
const LOCK_ICON =
  "M12,17A2,2 0 0,0 14,15C14,13.89 13.1,13 12,13A2,2 0 0,0 10,15A2,2 0 0,0 12,17M18,8A2,2 0 0,1 20,10V20A2,2 0 0,1 18,22H6A2,2 0 0,1 4,20V10C4,8.89 4.9,8 6,8H7V6A5,5 0 0,1 12,1A5,5 0 0,1 17,6V8H18M12,3A3,3 0 0,0 9,6V8H15V6A3,3 0 0,0 12,3Z";
const BACK_ICON = "M22,3H7C6.31,3 5.77,3.35 5.41,3.88L0,12L5.41,20.11C5.77,20.64 6.31,21 7,21H22A2,2 0 0,0 24,19V5A2,2 0 0,0 22,3M19,15.59L17.59,17L14,13.41L10.41,17L9,15.59L12.59,12L9,8.41L10.41,7L14,10.59L17.59,7L19,8.41L15.41,12";

export const lockIcon = (size = 22) =>
  `<svg width="${size}" height="${size}" viewBox="0 0 24 24" aria-hidden="true"><path d="${LOCK_ICON}" fill="currentColor"/></svg>`;

export const LOCK_STYLE = `
/* the curtain covers the whole panel and fits it exactly: the keypad grows
   and shrinks with the space (container units), nothing scrolls; only the
   HA menu button stays above it */
.lock { position: absolute; inset: 0; z-index: 30; container: lock / size; overflow: hidden; overscroll-behavior: contain; background: radial-gradient(120% 80% at 20% 10%, color-mix(in srgb, var(--accent-a) 28%, var(--primary-background-color)), transparent 60%), radial-gradient(120% 80% at 90% 100%, color-mix(in srgb, var(--accent-b) 24%, var(--primary-background-color)), transparent 60%), var(--primary-background-color); animation: lock-in .3s ease-out; }
.lock-inner { --fixed: 330px; --key: clamp(40px, min((100cqh - var(--fixed)) / 4.6, 20cqw), 88px); height: 100%; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: clamp(8px, 2.4cqh, 18px); padding: calc(var(--header-height, 56px) + 4px) 16px calc(12px + env(safe-area-inset-bottom)); box-sizing: border-box; }
.lock-inner > * { flex: none; }
.lock .lock-icon { width: 72px; height: 72px; border-radius: 50%; display: flex; align-items: center; justify-content: center; color: white; background: linear-gradient(135deg, var(--accent-a), var(--accent-b)); box-shadow: 0 10px 30px color-mix(in srgb, var(--accent-b) 40%, transparent); }
.lock h2 { margin: 0; font-size: 20px; font-weight: 500; text-align: center; }
.lock .lock-sub { color: var(--secondary-text-color); min-height: 20px; text-align: center; }
.lock .lock-sub.error { color: var(--error-color, #db4437); }
.lock .pin-dots { display: flex; gap: 14px; height: 18px; align-items: center; }
.lock .pin-dots i { width: 14px; height: 14px; border-radius: 50%; border: 2px solid var(--secondary-text-color); transition: background-color .15s, transform .15s; }
.lock .pin-dots i.on { background: var(--primary-text-color); border-color: var(--primary-text-color); transform: scale(1.1); }
.lock .pin-dots.shake { animation: shake .4s; }
.lock .keypad { display: grid; grid-template-columns: repeat(3, var(--key)); grid-auto-rows: var(--key); gap: calc(var(--key) / 5) calc(var(--key) / 3); }
.lock .keypad button { width: var(--key); height: var(--key); aspect-ratio: 1; border-radius: 50%; font-size: calc(var(--key) * .38); padding: 0; border: none; background: color-mix(in srgb, var(--card-background-color) 75%, transparent); box-shadow: var(--soft-shadow); display: inline-flex; align-items: center; justify-content: center; transition: transform .3s var(--spring), background-color .15s; }
.lock .keypad button:active:not(:disabled) { transform: scale(.9); background: color-mix(in srgb, var(--accent-a) 25%, var(--card-background-color)); }
.lock .keypad button.ghost { background: transparent; box-shadow: none; }
.lock .lock-stop { background: #E24B4A; border-color: #E24B4A; color: white; border-radius: 999px; padding: 0 22px; height: 44px; font-weight: 500; box-shadow: 0 4px 16px rgba(226, 75, 74, .35); }
.lock .lock-stop:hover:not(:disabled) { background: #c93b3a; border-color: #c93b3a; }
/* short screens (a phone on its side, a small window): the heading goes first */
@container lock (max-height: 620px) { .lock-inner { --fixed: 230px; } .lock .lock-icon { display: none; } }
@container lock (max-height: 460px) { .lock-inner { --fixed: 170px; } .lock h2 { display: none; } }
:host(.locked) .toolbar { z-index: 31; background: transparent; }
:host(.locked) .toolbar > :not(.menu), :host(.locked) .body { visibility: hidden; }
@keyframes lock-in { from { opacity: 0; } }
@keyframes shake { 20%, 60% { transform: translateX(-8px); } 40%, 80% { transform: translateX(8px); } }
`;

export class StudioLock {
  /** options: { host, t, ws(type, data), onStop(), onLocked(locked) } */
  constructor(options) {
    this.o = options;
    this.status = { enabled: false, lock_minutes: 5 };
    this.locked = false;
    this.pin = "";
    this.overlay = null;
    this.timer = null;
    this.onActivity = () => this.touch();
    this.onVisible = () => {
      if (document.visibilityState === "visible") this.check();
    };
    this.onKey = (event) => this.key(event);
  }

  async load() {
    try {
      this.status = await this.o.ws("studio/lock");
    } catch {
      this.status = { enabled: false, lock_minutes: 5 };
    }
    this.o.host.addEventListener("pointerdown", this.onActivity, true);
    this.o.host.addEventListener("keydown", this.onActivity, true);
    document.addEventListener("visibilitychange", this.onVisible);
    clearInterval(this.timer);
    this.timer = setInterval(() => this.check(), 10000);
    this.check();
  }

  destroy() {
    clearInterval(this.timer);
    this.o.host.removeEventListener("pointerdown", this.onActivity, true);
    this.o.host.removeEventListener("keydown", this.onActivity, true);
    document.removeEventListener("visibilitychange", this.onVisible);
    window.removeEventListener("keydown", this.onKey, true);
  }

  get idleMs() {
    return (this.status.lock_minutes || 5) * 60000;
  }

  lastActive() {
    try {
      return Number(sessionStorage.getItem(ACTIVE_KEY)) || 0;
    } catch {
      return this.memoryActive || 0;
    }
  }

  touch() {
    if (this.locked) return;
    this.memoryActive = Date.now();
    try {
      sessionStorage.setItem(ACTIVE_KEY, String(this.memoryActive));
    } catch {
      /* private mode: kept in memory */
    }
  }

  /** Lock when the PIN is on and nobody touched the panel for a while. */
  check() {
    if (!this.status.enabled || this.locked) return;
    if (Date.now() - this.lastActive() > this.idleMs) this.lock();
  }

  async setStatus(status) {
    this.status = status;
    if (!status.enabled && this.locked) this.unlocked();
    if (status.enabled) this.touch();
  }

  lock() {
    if (!this.status.enabled || this.locked) return;
    this.locked = true;
    this.pin = "";
    try {
      sessionStorage.removeItem(ACTIVE_KEY);
    } catch {
      this.memoryActive = 0;
    }
    this.render();
    this.o.host.classList.add("locked");
    window.addEventListener("keydown", this.onKey, true);
    this.o.onLocked?.(true);
  }

  unlocked() {
    this.locked = false;
    this.overlay?.remove();
    this.overlay = null;
    this.o.host.classList.remove("locked");
    window.removeEventListener("keydown", this.onKey, true);
    this.touch();
    this.o.onLocked?.(false);
  }

  render() {
    const t = this.o.t;
    const root = this.o.host.shadowRoot;
    this.overlay?.remove();
    const overlay = document.createElement("div");
    overlay.className = "lock";
    overlay.setAttribute("role", "dialog");
    overlay.setAttribute("aria-label", t("lock_title"));
    const keys = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "back", "0", ""];
    overlay.innerHTML = `<div class="lock-inner">
      <div class="lock-icon">${lockIcon(34)}</div>
      <h2>${escapeHtml(t("lock_title"))}</h2>
      <div class="lock-sub">${escapeHtml(t("lock_enter"))}</div>
      <div class="pin-dots" aria-hidden="true"></div>
      <div class="keypad">${keys
        .map((key) =>
          key === "back"
            ? `<button class="ghost" data-key="back" aria-label="⌫"><svg width="26" height="26" viewBox="0 0 24 24"><path d="${BACK_ICON}" fill="currentColor"/></svg></button>`
            : key
              ? `<button data-key="${key}">${key}</button>`
              : "<span></span>"
        )
        .join("")}</div>
      <button class="lock-stop">■ ${escapeHtml(t("stop_all"))}</button></div>`;
    overlay.querySelector(".keypad").addEventListener("click", (event) => {
      const button = event.target.closest("[data-key]");
      if (button) this.press(button.dataset.key);
    });
    overlay.querySelector(".lock-stop").addEventListener("click", () => this.o.onStop());
    root.append(overlay); // over the header too: one surface, sized to the panel
    this.overlay = overlay;
    this.dots();
  }

  dots() {
    const box = this.overlay?.querySelector(".pin-dots");
    if (!box) return;
    const length = this.status.length || 4;
    box.innerHTML = Array.from({ length }, (_, i) => `<i class="${i < this.pin.length ? "on" : ""}"></i>`).join("");
  }

  key(event) {
    if (!this.locked) return;
    if (/^\d$/.test(event.key)) this.press(event.key);
    else if (event.key === "Backspace") this.press("back");
    else if (event.key === "Enter") this.submit();
    else return;
    event.preventDefault();
    event.stopPropagation();
  }

  press(key) {
    if (this.busy) return;
    const length = this.status.length || 4;
    if (key === "back") this.pin = this.pin.slice(0, -1);
    else if (this.pin.length < length) this.pin += key;
    this.say(this.o.t("lock_enter"));
    this.dots();
    // like a phone: the last digit tries the PIN
    if (this.pin.length === length) this.submit();
  }

  say(text, error = false) {
    const sub = this.overlay?.querySelector(".lock-sub");
    if (!sub) return;
    sub.textContent = text;
    sub.classList.toggle("error", error);
  }

  async submit() {
    if (this.busy || this.pin.length < 4) return;
    this.busy = true;
    const pin = this.pin;
    let answer;
    try {
      answer = await this.o.ws("studio/unlock", { pin });
    } catch {
      answer = { ok: false, wait: 0 };
    }
    this.busy = false;
    if (answer.ok) {
      this.unlocked();
      return;
    }
    if (answer.wait) {
      this.pin = "";
      this.say(this.o.t("lock_wait", { s: answer.wait }), true);
      this.shake();
      return;
    }
    this.pin = "";
    this.say(this.o.t("lock_wrong"), true);
    this.shake();
  }

  shake() {
    const box = this.overlay?.querySelector(".pin-dots");
    this.dots();
    box?.classList.remove("shake");
    void box?.offsetWidth;
    box?.classList.add("shake");
  }
}
