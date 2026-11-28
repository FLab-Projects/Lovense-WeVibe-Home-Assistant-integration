// A dropdown in the studio's own style: native <select> lists look different
// on every system (and poor on Windows). Keyboard: arrows, Home/End, Enter,
// Space, Escape, Tab and type-to-find; the list flips up when there is no
// room below and closes on an outside click or scroll.

import { escapeHtml } from "./studio-model.js";

export const SELECT_STYLE = `
.sel { position: relative; display: inline-flex; min-width: 0; }
.sel-button { display: inline-flex; align-items: center; gap: 8px; width: 100%; justify-content: space-between; text-align: left; }
.sel-button .sel-label { pointer-events: none; display: inline-flex; align-items: center; gap: 8px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sel-button .sel-arrow { pointer-events: none; width: 10px; height: 10px; flex: none; opacity: .7; transition: transform .2s; }
.sel.open .sel-arrow { transform: rotate(180deg); }
.sel-pop { position: fixed; z-index: 20; min-width: 160px; max-height: min(320px, 60vh); overflow-y: auto; padding: 6px; border-radius: 14px; background: var(--card-background-color); color: var(--primary-text-color); border: 1px solid var(--divider-color); box-shadow: 0 12px 36px rgba(0, 0, 0, .24); animation: sel-in .16s cubic-bezier(.2, .8, .2, 1); scrollbar-width: thin; }
.sel-pop.up { animation-name: sel-in-up; }
.sel-option { display: flex; align-items: center; gap: 10px; padding: 9px 12px; border-radius: 10px; cursor: pointer; white-space: nowrap; transition: background-color .12s; }
.sel-option.active { background: var(--secondary-background-color); }
.sel-option.selected { color: var(--primary-color); font-weight: 500; }
.sel-option.selected::after { content: "✓"; margin-left: auto; padding-left: 12px; }
.sel-option.disabled { opacity: .45; cursor: default; }
.sel-option .sel-hint { color: var(--secondary-text-color); font-size: 12px; }
.sel-dot { width: 9px; height: 9px; border-radius: 50%; flex: none; }
@keyframes sel-in { from { opacity: 0; transform: translateY(-4px) scale(.98); } }
@keyframes sel-in-up { from { opacity: 0; transform: translateY(4px) scale(.98); } }
`;

const ARROW = `<svg class="sel-arrow" viewBox="0 0 10 10" aria-hidden="true"><path d="M1 3.5 L5 7 L9 3.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>`;

/**
 * options: [{ value, label, color?, hint?, disabled? }]
 * Returns the element; `element.value` reads/writes, `element.setOptions()`
 * replaces the list, `element.disabled` greys it out.
 */
export function createSelect({ options = [], value = null, onChange = null, className = "", ariaLabel = "", placeholder = "" } = {}) {
  const element = document.createElement("div");
  element.className = `sel ${className}`.trim();
  element.innerHTML = `<button type="button" class="sel-button ${className.includes("small") ? "small" : ""}" aria-haspopup="listbox" aria-expanded="false" aria-label="${escapeHtml(ariaLabel)}"><span class="sel-label"></span>${ARROW}</button>`;
  const button = element.querySelector(".sel-button");
  const labelBox = element.querySelector(".sel-label");
  let items = options;
  let current = value;
  let popup = null;
  let active = -1;
  let typed = "";
  let typedAt = 0;
  const cleanups = [];

  const optionHtml = (option) =>
    `${option.color ? `<span class="sel-dot" style="background:${option.color}"></span>` : ""}<span>${escapeHtml(option.label)}</span>${
      option.hint ? `<span class="sel-hint">${escapeHtml(option.hint)}</span>` : ""
    }`;

  const renderButton = () => {
    const option = items.find((item) => item.value === current);
    const html = option ? optionHtml({ ...option, hint: "" }) : `<span>${escapeHtml(placeholder)}</span>`;
    // unchanged: leave the nodes alone, a click that started on them must still land
    if (html !== labelBox.dataset.html) {
      labelBox.innerHTML = html;
      labelBox.dataset.html = html;
    }
  };

  const close = (focus = false) => {
    if (!popup) return;
    popup.remove();
    popup = null;
    element.classList.remove("open");
    button.setAttribute("aria-expanded", "false");
    while (cleanups.length) cleanups.pop()();
    if (focus) button.focus();
  };

  const choose = (index) => {
    const option = items[index];
    if (!option || option.disabled) return;
    close(true);
    if (option.value === current) return;
    current = option.value;
    renderButton();
    onChange?.(current);
  };

  const highlight = (index) => {
    if (!popup || !items.length) return;
    active = (index + items.length) % items.length;
    popup.querySelectorAll(".sel-option").forEach((node, i) => node.classList.toggle("active", i === active));
    popup.children[active]?.scrollIntoView({ block: "nearest" });
  };

  const place = () => {
    if (!popup) return;
    const rect = button.getBoundingClientRect();
    const below = window.innerHeight - rect.bottom;
    const height = Math.min(popup.scrollHeight, 320, window.innerHeight * 0.6);
    const up = below < height + 12 && rect.top > below;
    popup.classList.toggle("up", up);
    popup.style.minWidth = `${Math.max(rect.width, 160)}px`;
    const left = Math.min(rect.left, window.innerWidth - Math.max(rect.width, 160) - 8);
    popup.style.left = `${Math.max(8, left)}px`;
    popup.style.top = up ? "" : `${rect.bottom + 6}px`;
    popup.style.bottom = up ? `${window.innerHeight - rect.top + 6}px` : "";
  };

  const fill = () => {
    popup.innerHTML = items
      .map(
        (option, index) =>
          `<div class="sel-option ${option.value === current ? "selected" : ""} ${option.disabled ? "disabled" : ""}" role="option" data-index="${index}" aria-selected="${option.value === current}">${optionHtml(option)}</div>`
      )
      .join("");
  };

  const open = () => {
    if (popup || element.disabled || !items.length) return;
    const root = element.getRootNode();
    popup = document.createElement("div");
    popup.className = "sel-pop";
    popup.setAttribute("role", "listbox");
    fill();
    (root instanceof ShadowRoot ? root : document.body).append(popup);
    element.classList.add("open");
    button.setAttribute("aria-expanded", "true");
    place();
    highlight(Math.max(0, items.findIndex((item) => item.value === current)));
    popup.addEventListener("pointerdown", (event) => event.preventDefault()); // keep focus on the button
    popup.addEventListener("click", (event) => {
      const node = event.target.closest(".sel-option");
      if (node) choose(Number(node.dataset.index));
    });
    popup.addEventListener("pointermove", (event) => {
      const node = event.target.closest(".sel-option");
      if (node && Number(node.dataset.index) !== active) highlight(Number(node.dataset.index));
    });
    const outside = (event) => {
      if (!event.composedPath().some((node) => node === element || node === popup)) close();
    };
    const onScroll = (event) => {
      if (!popup?.contains(event.target)) close();
    };
    window.addEventListener("pointerdown", outside, true);
    window.addEventListener("scroll", onScroll, true);
    window.addEventListener("resize", place);
    cleanups.push(
      () => window.removeEventListener("pointerdown", outside, true),
      () => window.removeEventListener("scroll", onScroll, true),
      () => window.removeEventListener("resize", place)
    );
  };

  button.addEventListener("click", () => (popup ? close() : open()));
  button.addEventListener("keydown", (event) => {
    const key = event.key;
    if (!popup) {
      if (["ArrowDown", "ArrowUp", "Enter", " "].includes(key)) {
        event.preventDefault();
        open();
      }
      return;
    }
    if (key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      close(true);
    } else if (key === "ArrowDown") {
      event.preventDefault();
      highlight(active + 1);
    } else if (key === "ArrowUp") {
      event.preventDefault();
      highlight(active - 1);
    } else if (key === "Home") {
      event.preventDefault();
      highlight(0);
    } else if (key === "End") {
      event.preventDefault();
      highlight(items.length - 1);
    } else if (key === "Enter" || key === " ") {
      event.preventDefault();
      choose(active);
    } else if (key === "Tab") {
      close();
    } else if (key.length === 1) {
      // type to find
      const now = performance.now();
      typed = now - typedAt > 700 ? key.toLowerCase() : typed + key.toLowerCase();
      typedAt = now;
      const found = items.findIndex((item) => item.label.toLowerCase().startsWith(typed));
      if (found >= 0) highlight(found);
    }
  });

  Object.defineProperty(element, "value", {
    get: () => current,
    set: (next) => {
      current = next;
      renderButton();
    },
  });
  Object.defineProperty(element, "disabled", {
    get: () => button.disabled,
    set: (state) => {
      button.disabled = !!state;
      if (state) close();
    },
  });
  element.setOptions = (next, nextValue = current) => {
    items = next;
    current = nextValue;
    renderButton();
    if (!popup) return;
    // refreshed while open (the toy list reloads on press): keep it open
    if (!items.length) {
      close();
      return;
    }
    fill();
    place();
    highlight(Math.max(0, items.findIndex((item) => item.value === current)));
  };
  element.close = close;
  renderButton();
  return element;
}
