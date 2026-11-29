// Settings: the gear in the header. Three tabs in one dialog — Appearance
// (accent colours, haptics, reduce motion), Security (the PIN lock) and
// About (logo, version, links, licence, author).

import { escapeHtml } from "./studio-model.js";
import { openDialog } from "./studio-dialogs.js";
import { haptic, loadTheme, themeForm } from "./studio-theme.js";

export const GEAR_ICON =
  "M12,15.5A3.5,3.5 0 0,1 8.5,12A3.5,3.5 0 0,1 12,8.5A3.5,3.5 0 0,1 15.5,12A3.5,3.5 0 0,1 12,15.5M19.43,12.97C19.47,12.65 19.5,12.33 19.5,12C19.5,11.67 19.47,11.34 19.43,11L21.54,9.37C21.73,9.22 21.78,8.95 21.66,8.73L19.66,5.27C19.54,5.05 19.27,4.96 19.05,5.05L16.56,6.05C16.04,5.66 15.5,5.32 14.87,5.07L14.5,2.42C14.46,2.18 14.25,2 14,2H10C9.75,2 9.54,2.18 9.5,2.42L9.13,5.07C8.5,5.32 7.96,5.66 7.44,6.05L4.95,5.05C4.73,4.96 4.46,5.05 4.34,5.27L2.34,8.73C2.21,8.95 2.27,9.22 2.46,9.37L4.57,11C4.53,11.34 4.5,11.67 4.5,12C4.5,12.33 4.53,12.65 4.57,12.97L2.46,14.63C2.27,14.78 2.21,15.05 2.34,15.27L4.34,18.73C4.46,18.95 4.73,19.03 4.95,18.95L7.44,17.94C7.96,18.34 8.5,18.68 9.13,18.93L9.5,21.58C9.54,21.82 9.75,22 10,22H14C14.25,22 14.46,21.82 14.5,21.58L14.87,18.93C15.5,18.67 16.04,18.34 16.56,17.94L19.05,18.95C19.27,19.03 19.54,18.95 19.66,18.73L21.66,15.27C21.78,15.05 21.73,14.78 21.54,14.63L19.43,12.97Z";

const REPO = "https://github.com/FLab-Projects/Lovense-WeVibe-Home-Assistant-integration";
const AUTHOR = "https://github.com/FLab-Projects";

const PATHS = {
  theme:
    "M17.5,12A1.5,1.5 0 0,1 16,10.5A1.5,1.5 0 0,1 17.5,9A1.5,1.5 0 0,1 19,10.5A1.5,1.5 0 0,1 17.5,12M14.5,8A1.5,1.5 0 0,1 13,6.5A1.5,1.5 0 0,1 14.5,5A1.5,1.5 0 0,1 16,6.5A1.5,1.5 0 0,1 14.5,8M9.5,8A1.5,1.5 0 0,1 8,6.5A1.5,1.5 0 0,1 9.5,5A1.5,1.5 0 0,1 11,6.5A1.5,1.5 0 0,1 9.5,8M6.5,12A1.5,1.5 0 0,1 5,10.5A1.5,1.5 0 0,1 6.5,9A1.5,1.5 0 0,1 8,10.5A1.5,1.5 0 0,1 6.5,12M12,3A9,9 0 0,0 3,12A9,9 0 0,0 12,21A1.5,1.5 0 0,0 13.5,19.5C13.5,19.11 13.35,18.76 13.11,18.5C12.88,18.23 12.73,17.88 12.73,17.5A1.5,1.5 0 0,1 14.23,16H16A5,5 0 0,0 21,11C21,6.58 16.97,3 12,3Z",
  security:
    "M12,17A2,2 0 0,0 14,15C14,13.89 13.1,13 12,13A2,2 0 0,0 10,15A2,2 0 0,0 12,17M18,8A2,2 0 0,1 20,10V20A2,2 0 0,1 18,22H6A2,2 0 0,1 4,20V10C4,8.89 4.9,8 6,8H7V6A5,5 0 0,1 12,1A5,5 0 0,1 17,6V8H18M12,3A3,3 0 0,0 9,6V8H15V6A3,3 0 0,0 12,3Z",
  about:
    "M11,9H13V7H11M12,20C7.59,20 4,16.41 4,12C4,7.59 7.59,4 12,4C16.41,4 20,7.59 20,12C20,16.41 16.41,20 12,20M12,2A10,10 0 0,0 2,12A10,10 0 0,0 12,22A10,10 0 0,0 22,12A10,10 0 0,0 12,2M11,17H13V11H11V17Z",
  github:
    "M12,2A10,10 0 0,0 2,12C2,16.42 4.87,20.17 8.84,21.5C9.34,21.58 9.5,21.27 9.5,21C9.5,20.77 9.5,20.14 9.5,19.31C6.73,19.91 6.14,17.97 6.14,17.97C5.68,16.81 5.03,16.5 5.03,16.5C4.12,15.88 5.1,15.9 5.1,15.9C6.1,15.97 6.63,16.93 6.63,16.93C7.5,18.45 8.97,18 9.54,17.76C9.63,17.11 9.89,16.67 10.17,16.42C7.95,16.17 5.62,15.31 5.62,11.5C5.62,10.39 6,9.5 6.65,8.79C6.55,8.54 6.2,7.5 6.75,6.15C6.75,6.15 7.59,5.88 9.5,7.17C10.29,6.95 11.15,6.84 12,6.84C12.85,6.84 13.71,6.95 14.5,7.17C16.41,5.88 17.25,6.15 17.25,6.15C17.8,7.5 17.45,8.54 17.35,8.79C18,9.5 18.38,10.39 18.38,11.5C18.38,15.32 16.04,16.16 13.81,16.41C14.17,16.72 14.5,17.33 14.5,18.26C14.5,19.6 14.5,20.68 14.5,21.09C14.5,21.36 14.66,21.67 15.17,21.58C19.14,20.16 22,16.42 22,12A10,10 0 0,0 12,2Z",
  docs: "M19,2L14,6.5V17.5L19,13V2M6.5,5C4.55,5 2.45,5.4 1,6.5V21.16C1,21.41 1.25,21.66 1.5,21.66C1.6,21.66 1.65,21.59 1.75,21.59C3.1,20.94 5.05,20.5 6.5,20.5C8.45,20.5 10.55,20.9 12,22C13.35,21.15 15.8,20.5 17.5,20.5C19.15,20.5 20.85,20.81 22.25,21.56C22.35,21.61 22.4,21.59 22.5,21.59C22.75,21.59 23,21.34 23,21.09V6.5C22.4,6.05 21.75,5.75 21,5.5V19C19.9,18.65 18.7,18.5 17.5,18.5C15.8,18.5 13.35,19.15 12,20V6.5C10.55,5.4 8.45,5 6.5,5Z",
  news: "M19,1L17.74,3.75L15,5L17.74,6.26L19,9L20.25,6.26L23,5L20.25,3.75M9,4L6.5,9.5L1,12L6.5,14.5L9,20L11.5,14.5L17,12L11.5,9.5M19,15L17.74,17.75L15,19L17.74,20.25L19,23L20.25,20.25L23,19L20.25,17.75",
  bug: "M14,12H10V10H14M14,16H10V14H14M20,8H17.19C16.74,7.22 16.12,6.55 15.37,6.04L17,4.41L15.59,3L13.42,5.17C12.96,5.06 12.5,5 12,5C11.5,5 11.04,5.06 10.59,5.17L8.41,3L7,4.41L8.62,6.04C7.88,6.55 7.26,7.22 6.81,8H4V10H6.09C6.04,10.33 6,10.66 6,11V12H4V14H6V15C6,15.34 6.04,15.67 6.09,16H4V18H6.81C7.85,19.79 9.78,21 12,21C14.22,21 16.15,19.79 17.19,18H20V16H17.91C17.96,15.67 18,15.34 18,15V14H20V12H18V11C18,10.66 17.96,10.33 17.91,10H20V8Z",
  open: "M14,3V5H17.59L7.76,14.83L9.17,16.24L19,6.41V10H21V3M19,19H5V5H12V3H5C3.89,3 3,3.9 3,5V19A2,2 0 0,0 5,21H19A2,2 0 0,0 21,19V12H19V19Z",
};

const svg = (name, size = 20) =>
  `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="${PATHS[name]}"/></svg>`;

/** The Pattern Studio logo in the chosen accent colours; a light runs along the wave. */
export function logoSvg(size = 112, animated = true) {
  const wave = (phase, amp, mid) => {
    let d = "";
    for (let x = 112; x <= 400; x += 8) {
      const y = mid - Math.sin(((x - 112) / 192) * Math.PI * 2 + phase) * amp;
      d += `${x === 112 ? "M" : "L"}${x} ${y.toFixed(1)} `;
    }
    return d.trim();
  };
  const main = wave(0.45, 62, 262);
  const motion = animated
    ? `<animateMotion dur="5s" repeatCount="indefinite" calcMode="linear" keyPoints="0;1;0" keyTimes="0;.5;1" path="${main}"/>`
    : "";
  return `<svg class="logo-mark" width="${size}" height="${size}" viewBox="0 0 512 512" aria-hidden="true">
    <defs>
      <linearGradient id="ps-bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" style="stop-color: var(--accent-a)"/><stop offset="1" style="stop-color: var(--accent-b)"/></linearGradient>
      <radialGradient id="ps-shine" cx=".25" cy=".12" r=".8"><stop offset="0" stop-color="#fff" stop-opacity=".32"/><stop offset=".55" stop-color="#fff" stop-opacity="0"/></radialGradient>
      <filter id="ps-glow" x="-100%" y="-100%" width="300%" height="300%"><feGaussianBlur stdDeviation="10"/></filter>
    </defs>
    <rect x="24" y="24" width="464" height="464" rx="120" fill="url(#ps-bg)"/>
    <rect x="24" y="24" width="464" height="464" rx="120" fill="url(#ps-shine)"/>
    <path d="${wave(2.1, 40, 272)}" fill="none" stroke="#fff" stroke-opacity=".35" stroke-width="16" stroke-linecap="round"/>
    <path d="${main}" fill="none" stroke="#fff" stroke-width="30" stroke-linecap="round" stroke-linejoin="round"/>
    <g><circle r="34" fill="#fff" opacity=".6" filter="url(#ps-glow)"/><circle r="20" fill="#fff"/>${motion}</g>
  </svg>`;
}

export const SETTINGS_STYLE = `
.dialog.settings { width: min(600px, 100%); min-height: min(760px, calc(100% - 32px)); display: flex; flex-direction: column; }
.dialog.settings .content { flex: 1; width: 100%; align-self: stretch; }
.set-tabs { display: flex; padding: 4px; gap: 2px; border-radius: 999px; background: var(--secondary-background-color); margin: 4px 0 18px; }
.set-tabs button { flex: 1; height: 38px; border: none; border-radius: 999px; background: transparent; color: var(--secondary-text-color); display: inline-flex; align-items: center; justify-content: center; gap: 8px; padding: 0 10px; }
.set-tabs button.on { background: var(--card-background-color); color: var(--primary-color); box-shadow: 0 1px 4px rgba(0, 0, 0, .15); font-weight: 500; }
.set-tabs button:hover:not(.on):not(:disabled) { background: transparent; color: var(--primary-text-color); }
.set-pane[hidden] { display: none; }
.set-status { display: flex; align-items: center; gap: 12px; padding: 12px 16px; border-radius: 16px; background: var(--secondary-background-color); line-height: 1.4; }
.set-status svg { flex: none; color: var(--secondary-text-color); }
.set-status.on { background: color-mix(in srgb, var(--accent-a) 12%, var(--card-background-color)); }
.set-status.on svg { color: var(--accent-a); }
.set-pin-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0 12px; }
.set-row { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 16px; }
.set-row button { border-radius: 999px; }
.set-note { font-size: 13px; color: var(--secondary-text-color); margin: 12px 2px 0; line-height: 1.5; }
.set-note.ok { color: #1D9E75; }
.set-note.bad { color: var(--error-color, #db4437); }
.about { display: grid; justify-items: center; text-align: center; gap: 6px; padding: 4px 0 2px; }
.about .logo-mark { filter: drop-shadow(0 14px 28px color-mix(in srgb, var(--accent-b) 40%, transparent)); margin-bottom: 8px; }
.about-name { font-size: 26px; font-weight: 700; letter-spacing: -.02em; }
.about-name span { background: linear-gradient(100deg, var(--accent-a), var(--accent-b)); -webkit-background-clip: text; background-clip: text; color: transparent; }
.about-sub { color: var(--secondary-text-color); }
.about-version { display: inline-flex; align-items: center; height: 26px; padding: 0 12px; border-radius: 999px; font-size: 12px; font-variant-numeric: tabular-nums; background: var(--secondary-background-color); margin-top: 4px; }
.about-text { margin: 12px 8px 4px; line-height: 1.55; max-width: 440px; }
.about-links { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; width: 100%; margin-top: 12px; }
.about-links a { display: flex; align-items: center; gap: 10px; padding: 12px 14px; border-radius: 16px; text-decoration: none; color: var(--primary-text-color); background: var(--secondary-background-color); text-align: left; transition: background-color .15s; }
.about-links a:hover { background: color-mix(in srgb, var(--accent-a) 12%, var(--secondary-background-color)); }
.about-links a svg:first-child { flex: none; color: var(--accent-a); }
.about-links a span { flex: 1; }
.about-links a svg:last-child { flex: none; color: var(--secondary-text-color); opacity: .6; }
.about-legal { margin: 16px 6px 0; font-size: 12px; line-height: 1.55; color: var(--secondary-text-color); }
.about-legal a, .about-credit a { color: inherit; }
.about-credit { margin-top: 12px; font-size: 14px; }
.about-credit a { font-weight: 600; text-decoration: none; background: linear-gradient(100deg, var(--accent-a), var(--accent-b)); -webkit-background-clip: text; background-clip: text; color: transparent; }
@media (max-width: 640px) {
  .set-tabs button .tab-text { display: none; }
  .set-tabs button.on .tab-text { display: inline; }
  .set-pin-grid, .about-links { grid-template-columns: 1fr; }
}
`;

/**
 * studio: { t, root, lang, version, isAdmin, lock, ws(type, data), toast(text), onTheme() }
 */
export async function openSettings(studio, tab = "theme") {
  const t = studio.t;
  const form = themeForm(t, studio.host, studio.onTheme);
  const tabs = ["theme", "security", "about"];
  const ru = studio.lang === "ru";
  const docs = `${REPO}${ru ? "/blob/main/README.ru.md" : "#readme"}`;
  const link = (href, icon, label) =>
    `<a href="${href}" target="_blank" rel="noopener">${svg(icon, 22)}<span>${escapeHtml(label)}</span>${svg("open", 16)}</a>`;
  const content = `
    <div class="set-tabs" role="tablist">${tabs
      .map((id) => `<button role="tab" data-tab="${id}" aria-selected="${id === tab}" class="${id === tab ? "on" : ""}">${svg(id, 18)}<span class="tab-text">${escapeHtml(t(`settings_${id}`))}</span></button>`)
      .join("")}</div>
    <div class="set-pane" data-pane="theme" ${tab === "theme" ? "" : "hidden"}>
      <p class="hint" style="margin-top:0">${escapeHtml(t("theme_hint"))}</p>${form.html}
    </div>
    <div class="set-pane" data-pane="security" ${tab === "security" ? "" : "hidden"}></div>
    <div class="set-pane" data-pane="about" ${tab === "about" ? "" : "hidden"}>
      <div class="about">
        ${logoSvg(112, !loadTheme().calm)}
        <div class="about-name">Pattern <span>Studio</span></div>
        <div class="about-sub">${escapeHtml(t("about_sub"))}</div>
        ${studio.version ? `<span class="about-version">v${escapeHtml(studio.version)}</span>` : ""}
        <p class="about-text">${escapeHtml(t("about_text"))}</p>
        <div class="about-links">
          ${link(REPO, "github", t("about_source"))}
          ${link(docs, "docs", t("about_docs"))}
          ${link(`${REPO}/blob/main/CHANGELOG.md`, "news", t("about_changes"))}
          ${link(`${REPO}/issues/new/choose`, "bug", t("about_issue"))}
        </div>
        <p class="about-legal">${escapeHtml(t("about_legal"))}</p>
        <div class="about-credit">For ❤️ by <a href="${AUTHOR}" target="_blank" rel="noopener">f1x6r</a></div>
      </div>
    </div>`;

  const renderSecurity = (pane, note = "", kind = "") => {
    const status = studio.lock.status;
    const on = !!status.enabled;
    const state = `<div class="set-status ${on ? "on" : ""}">${svg("security", 24)}<span>${escapeHtml(
      on ? t("pin_on", { minutes: status.lock_minutes || 5 }) : t("pin_off")
    )}</span></div>`;
    const message = note ? `<p class="set-note ${kind}">${escapeHtml(note)}</p>` : "";
    if (!studio.isAdmin) {
      pane.innerHTML = `${state}<p class="set-note">${escapeHtml(t("pin_admin_only"))}</p>${
        on ? `<div class="set-row"><button class="primary" data-sec="lock">${escapeHtml(t("lock_now"))}</button></div>` : ""
      }${message}`;
      return;
    }
    pane.innerHTML = `${state}
      <p class="set-note">${escapeHtml(t("pin_hint"))}</p>
      <div class="set-pin-grid">
        <div><label class="field">${escapeHtml(t(on ? "pin_change" : "pin_new"))}</label><input class="pin-1" type="password" inputmode="numeric" autocomplete="new-password" maxlength="8"></div>
        <div><label class="field">${escapeHtml(t("pin_repeat"))}</label><input class="pin-2" type="password" inputmode="numeric" autocomplete="new-password" maxlength="8"></div>
      </div>
      <label class="field">${escapeHtml(t("pin_auto"))}</label>
      <input class="pin-minutes" type="number" min="1" max="240" step="1" value="${status.lock_minutes || 5}">
      <div class="set-row">
        <button class="primary" data-sec="save">${escapeHtml(t("pin_save"))}</button>
        ${on ? `<button data-sec="lock">${escapeHtml(t("lock_now"))}</button><button class="danger" data-sec="remove">${escapeHtml(t("pin_remove"))}</button>` : ""}
      </div>${message}`;
  };

  const security = async (pane, action, close) => {
    if (action === "lock") {
      close("lock");
      return;
    }
    const minutes = Math.min(240, Math.max(1, Math.round(Number(pane.querySelector(".pin-minutes")?.value) || 5)));
    const enabled = studio.lock.status.enabled;
    try {
      if (action === "remove") {
        await studio.lock.setStatus(await studio.ws("studio/set_pin", { pin: null, lock_minutes: minutes }));
        renderSecurity(pane, t("pin_removed"), "ok");
        return;
      }
      const pin = pane.querySelector(".pin-1").value.trim();
      const again = pane.querySelector(".pin-2").value.trim();
      if (!pin && !again && enabled) {
        // only the minutes changed: no "pin" keeps the PIN
        await studio.lock.setStatus(await studio.ws("studio/set_pin", { lock_minutes: minutes }));
        renderSecurity(pane, t("saved"), "ok");
        return;
      }
      if (!/^\d{4,8}$/.test(pin)) return renderSecurity(pane, t("pin_bad"), "bad");
      if (pin !== again) return renderSecurity(pane, t("pin_mismatch"), "bad");
      await studio.lock.setStatus(await studio.ws("studio/set_pin", { pin, lock_minutes: minutes }));
      haptic([6, 40, 10]);
      renderSecurity(pane, t("pin_saved"), "ok");
    } catch (err) {
      renderSecurity(pane, err?.message || t("error"), "bad");
    }
  };

  const { action } = await openDialog(studio.root, {
    title: t("settings_title"),
    content,
    actions: [{ id: "done", label: t("close"), kind: "primary" }],
    onOpen: (dialog, close) => {
      dialog.classList.add("settings");
      form.bind(dialog);
      const pane = dialog.querySelector('[data-pane="security"]');
      renderSecurity(pane);
      pane.addEventListener("click", (event) => {
        const button = event.target.closest("[data-sec]");
        if (button) security(pane, button.dataset.sec, close);
      });
      dialog.querySelector(".set-tabs").addEventListener("click", (event) => {
        const button = event.target.closest("[data-tab]");
        if (!button) return;
        haptic(6);
        dialog.querySelectorAll("[data-tab]").forEach((b) => {
          b.classList.toggle("on", b === button);
          b.setAttribute("aria-selected", String(b === button));
        });
        dialog.querySelectorAll("[data-pane]").forEach((p) => (p.hidden = p.dataset.pane !== button.dataset.tab));
      });
    },
  });
  if (action === "lock") studio.lock.lock();
}
