// In-panel dialogs (no window.confirm/alert: those look out of place on
// phones and in the companion apps).

import { escapeHtml } from "./studio-model.js";

export const DIALOG_STYLE = `
.dialog-backdrop { position: fixed; inset: 0; z-index: 10; display: flex; align-items: center; justify-content: center; padding: 16px; background: rgba(0, 0, 0, .4); backdrop-filter: blur(4px); animation: fade .18s ease-out; }
.dialog { width: min(520px, 100%); max-height: calc(100% - 32px); overflow: auto; background: var(--card-background-color); color: var(--primary-text-color); border-radius: 24px; padding: 24px; box-shadow: 0 20px 60px rgba(0, 0, 0, .3); animation: dialog-in .28s cubic-bezier(.2, .9, .3, 1.15); }
.dialog h2 { margin: 0 0 8px; font-size: 18px; font-weight: 500; }
.dialog .text { margin: 0 0 16px; color: var(--secondary-text-color); line-height: 1.5; }
.dialog .actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 16px; flex-wrap: wrap; }
.dialog .error { color: var(--error-color, #db4437); font-size: 13px; margin-top: 8px; }
.dialog .error:empty { display: none; }
.dialog label.field { display: block; margin: 12px 0 4px; font-size: 13px; color: var(--secondary-text-color); }
.dialog input:not([type=checkbox]):not([type=range]), .dialog select, .dialog textarea { width: 100%; }
.dialog textarea { min-height: 80px; resize: vertical; font-family: var(--code-font-family, monospace); font-size: 12px; padding: 8px; border-radius: 8px; border: 1px solid var(--divider-color); background: var(--secondary-background-color); color: var(--primary-text-color); }
button.danger { background: var(--error-color, #db4437); color: white; border-color: var(--error-color, #db4437); }
@keyframes fade { from { opacity: 0; } }
@keyframes dialog-in { from { transform: translateY(12px) scale(.96); opacity: 0; } }
.dialog .actions button { border-radius: 999px; padding: 0 18px; }
`;

/**
 * Open a dialog inside `root` (a shadow root).
 *
 * actions: [{id, label, kind: "primary" | "danger" | undefined}]
 * validate(element, actionId) -> "" to close, error text to show it and stay
 *   open, or true to stay open silently (for actions like "copy")
 * onOpen(element, close) -> wire extra behaviour
 * Resolves to {action, element}; Escape and the backdrop resolve "cancel".
 */
export function openDialog(root, { title, text = "", content = "", actions, validate, onOpen }) {
  return new Promise((resolve) => {
    const backdrop = document.createElement("div");
    backdrop.className = "dialog-backdrop";
    backdrop.innerHTML = `
      <div class="dialog" role="dialog" aria-modal="true" aria-label="${escapeHtml(title)}">
        <h2>${escapeHtml(title)}</h2>
        ${text ? `<p class="text">${escapeHtml(text)}</p>` : ""}
        <div class="content">${content}</div>
        <div class="error" role="alert"></div>
        <div class="actions">${actions
          .map(
            (action) =>
              `<button data-action="${escapeHtml(action.id)}" class="${action.kind || ""}">${escapeHtml(action.label)}</button>`
          )
          .join("")}</div>
      </div>`;
    const dialog = backdrop.querySelector(".dialog");
    const error = backdrop.querySelector(".error");

    const close = (action) => {
      document.removeEventListener("keydown", onKey, true);
      backdrop.remove();
      resolve({ action, element: dialog });
    };
    const onKey = (event) => {
      if (event.key === "Escape") {
        event.stopPropagation();
        close("cancel");
      }
    };
    document.addEventListener("keydown", onKey, true);
    backdrop.addEventListener("pointerdown", (event) => {
      if (event.target === backdrop) close("cancel");
    });
    backdrop.querySelector(".actions").addEventListener("click", async (event) => {
      const button = event.target.closest("button[data-action]");
      if (!button) return;
      const action = button.dataset.action;
      if (action !== "cancel" && validate) {
        const buttons = [...backdrop.querySelectorAll(".actions button")];
        buttons.forEach((item) => (item.disabled = true));
        let problem;
        try {
          problem = await validate(dialog, action);
        } finally {
          buttons.forEach((item) => (item.disabled = false));
        }
        if (problem) {
          error.textContent = problem === true ? "" : problem;
          return;
        }
      }
      close(action);
    });
    dialog.addEventListener("input", () => {
      error.textContent = "";
    });
    root.append(backdrop);
    onOpen?.(dialog, close);
    const focus =
      // text fields only: focusing a colour input opens its picker on some phones
      dialog.querySelector("input:not([type=checkbox]):not([type=file]):not([type=color]):not([type=range]), textarea") ||
      dialog.querySelector("button.primary, button.danger") ||
      dialog.querySelector("button");
    focus?.focus();
  });
}

/** Yes/no question; resolves true when confirmed. */
export async function confirmDialog(root, { title, text, confirm, cancel, danger = false }) {
  const { action } = await openDialog(root, {
    title,
    text,
    actions: [
      { id: "cancel", label: cancel },
      { id: "confirm", label: confirm, kind: danger ? "danger" : "primary" },
    ],
  });
  return action === "confirm";
}

/** Short message on the Home Assistant toast bar. */
export function toast(host, message) {
  host.dispatchEvent(
    new CustomEvent("hass-notification", { detail: { message }, bubbles: true, composed: true })
  );
}


export const POWER_ICON =
  "M16.56,5.44L15.11,6.89C16.84,7.94 18,9.83 18,12A6,6 0 0,1 12,18A6,6 0 0,1 6,12C6,9.83 7.16,7.94 8.88,6.88L7.44,5.44C5.36,6.88 4,9.28 4,12A8,8 0 0,0 12,20A8,8 0 0,0 20,12C20,9.28 18.64,6.88 16.56,5.44M13,3H11V13H13";

/**
 * Switch a toy off — completely, like a long press of its button — after asking.
 * It comes back only with the button on the toy itself.
 */
export async function powerOff(root, t, hass, name, entityId) {
  const { action } = await openDialog(root, {
    title: t("power_off_title", { name }),
    text: t("power_off_text"),
    actions: [
      { id: "cancel", label: t("cancel") },
      { id: "off", label: t("power_off"), kind: "danger" },
    ],
  });
  if (action !== "off") return false;
  await hass.callService("button", "press", { entity_id: entityId });
  return true;
}
