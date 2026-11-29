// Create mode's start page: begin a new pattern (draw, record, import, from
// audio) or open one from the library — a grid of cards with thumbnails.

import { CATEGORY_COLORS, escapeHtml, trackColor } from "./studio-model.js";
import { haptic, previewSvg } from "./studio-theme.js";

const TILE_ICONS = {
  new: "M19,13H13V19H11V13H5V11H11V5H13V11H19V13Z",
  record: "M12,2A10,10 0 0,0 2,12A10,10 0 0,0 12,22A10,10 0 0,0 22,12A10,10 0 0,0 12,2M12,7A5,5 0 0,1 17,12A5,5 0 0,1 12,17A5,5 0 0,1 7,12A5,5 0 0,1 12,7Z",
  import: "M14,2H6A2,2 0 0,0 4,4V20A2,2 0 0,0 6,22H18A2,2 0 0,0 20,20V8L14,2M18,20H6V4H13V9H18V20M12,11L16,15H13V19H11V15H8L12,11Z",
  audio: "M12,3V12.26C11.5,12.09 11,12 10.5,12C8,12 6,14 6,16.5C6,19 8,21 10.5,21C13,21 15,19 15,16.5V6H19V3H12Z",
  back: "M20,11V13H8L13.5,18.5L12.08,19.92L4.16,12L12.08,4.08L13.5,5.5L8,11H20Z",
  pencil:
    "M20.71,7.04C21.1,6.65 21.1,6 20.71,5.63L18.37,3.29C18,2.9 17.35,2.9 16.96,3.29L15.12,5.12L18.87,8.87M3,17.25V21H6.75L17.81,9.93L14.06,6.18L3,17.25Z",
  more: "M12,16A2,2 0 0,1 14,18A2,2 0 0,1 12,20A2,2 0 0,1 10,18A2,2 0 0,1 12,16M12,10A2,2 0 0,1 14,12A2,2 0 0,1 12,14A2,2 0 0,1 10,12A2,2 0 0,1 12,10M12,4A2,2 0 0,1 14,6A2,2 0 0,1 12,8A2,2 0 0,1 10,6A2,2 0 0,1 12,4Z",
  heart: "M12,21.35L10.55,20.03C5.4,15.36 2,12.27 2,8.5C2,5.41 4.42,3 7.5,3C9.24,3 10.91,3.81 12,5.08C13.09,3.81 14.76,3 16.5,3C19.58,3 22,5.41 22,8.5C22,12.27 18.6,15.36 13.45,20.03L12,21.35Z",
  heart_outline:
    "M12.1,18.55L12,18.65L11.89,18.55C7.14,14.24 4,11.39 4,8.5C4,6.5 5.5,5 7.5,5C9.04,5 10.54,6 11.07,7.36H12.93C13.46,6 14.96,5 16.5,5C18.5,5 20,6.5 20,8.5C20,11.39 16.86,14.24 12.1,18.55M16.5,3C14.76,3 13.09,3.81 12,5.08C10.91,3.81 9.24,3 7.5,3C4.42,3 2,5.41 2,8.5C2,12.27 5.4,15.36 10.55,20.03L12,21.35L13.45,20.03C18.6,15.36 22,12.27 22,8.5C22,5.41 19.58,3 16.5,3Z",
};

const svg = (name, size = 24) =>
  `<svg width="${size}" height="${size}" viewBox="0 0 24 24" aria-hidden="true"><path d="${TILE_ICONS[name]}" fill="currentColor"/></svg>`;

export const PICKER_STYLE = `
.picker { display: grid; gap: 18px; animation: rise .35s var(--ease) both; }
.picker-head { display: flex; align-items: center; gap: 10px; }
.picker-head h2 { margin: 0; font-size: 20px; font-weight: 500; flex: 1; }
.tiles { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
.tile { --c: var(--accent-a); display: flex; flex-direction: column; align-items: flex-start; gap: 6px; height: auto; padding: 16px; border-radius: 20px; text-align: left; white-space: normal; background: var(--card-background-color); box-shadow: var(--soft-shadow); transition: transform .35s var(--spring), box-shadow .2s, border-color .2s; }
.tile:hover:not(:disabled) { transform: translateY(-2px); box-shadow: 0 10px 26px color-mix(in srgb, var(--c) 22%, transparent); border-color: var(--c); background: var(--card-background-color); }
.tile:active:not(:disabled) { transform: scale(.97); }
.tile .tile-icon { width: 40px; height: 40px; border-radius: 12px; display: inline-flex; align-items: center; justify-content: center; color: white; background: var(--c); box-shadow: 0 4px 12px color-mix(in srgb, var(--c) 35%, transparent); }
.tile.primary-tile .tile-icon { background: linear-gradient(135deg, var(--accent-a), var(--accent-b)); }
.tile strong { font-weight: 500; font-size: 15px; }
.tile span { color: var(--secondary-text-color); font-size: 12px; line-height: 1.4; }
.picker-tools { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
.picker-tools .search { flex: 1; min-width: 180px; margin: 0; height: 40px; }
.picker-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 12px; }
.pcard { --row-color: var(--accent-a); position: relative; display: grid; gap: 8px; padding: 10px 10px 12px; border-radius: 18px; cursor: pointer; background: var(--card-background-color); border: 1px solid var(--divider-color); transition: transform .35s var(--spring), box-shadow .2s, border-color .2s; animation: pop .3s var(--ease) both; }
.pcard:hover { transform: translateY(-2px); box-shadow: 0 10px 24px color-mix(in srgb, var(--row-color) 20%, transparent); border-color: color-mix(in srgb, var(--row-color) 50%, var(--divider-color)); }
.pcard:active { transform: scale(.97); }
.pcard.leaving { transition: opacity .25s, transform .25s var(--ease); opacity: 0; transform: scale(.92); }
.pcard.selected { border-color: var(--row-color); box-shadow: 0 0 0 2px color-mix(in srgb, var(--row-color) 35%, transparent); }
.pcard .thumb-box { height: 64px; border-radius: 12px; background: linear-gradient(180deg, color-mix(in srgb, var(--row-color) 10%, transparent), color-mix(in srgb, var(--row-color) 3%, transparent)); overflow: hidden; }
.pcard .thumb { width: 100%; height: 100%; display: block; }
.pcard .pname { font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pcard .pmeta { padding-right: 64px; }
.pcard .pmeta { display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
.pcard .pmore { position: absolute; right: 38px; bottom: 6px; width: 32px; height: 32px; padding: 0; border: none; border-radius: 50%; background: transparent; display: inline-flex; align-items: center; justify-content: center; color: var(--secondary-text-color); opacity: 0; transition: opacity .2s; }
.pcard:hover .pmore, .pcard .pmore:focus-visible { opacity: 1; }
.pcard svg { pointer-events: none; }
.pcard .pfav { position: absolute; right: 6px; bottom: 6px; width: 32px; height: 32px; padding: 0; border: none; border-radius: 50%; background: transparent; display: inline-flex; align-items: center; justify-content: center; color: var(--secondary-text-color); transition: transform .35s var(--spring); }
.pcard .pfav.fav { color: #E0457B; }
.pcard .pfav.pop { animation: heart .45s var(--spring); }
.picker-empty { padding: 32px; text-align: center; color: var(--secondary-text-color); }
@media (max-width: 760px) { .tiles { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (hover: none) { .pcard .pmore { opacity: 1; } }
@media (max-width: 640px) { .picker-grid { grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 10px; } .tile { padding: 12px; } .tile span { display: none; } }
`;

const fmt = (ms) => {
  const s = Math.round((ms || 0) / 1000);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
};

export class Picker {
  /**
   * options: { t, library() -> summaries, favorites() -> ids, selectedId() ,
   *            onOpen(id), onAction("new"|"record"|"import"|"audio"),
   *            onFavorite(id, favorite) -> Promise, onBack() | null }
   */
  constructor(options) {
    this.o = options;
    this.search = "";
    this.filter = "all";
    this.container = null;
  }

  /** resume: {name, dirty} of the pattern left in the editor, or null. */
  render(container, { resume = null } = {}) {
    this.container = container;
    const t = this.o.t;
    const tiles = [
      ["new", "pick_new", "pick_new_hint", "var(--accent-a)", "primary-tile"],
      ["record", "record", "pick_record_hint", "#E24B4A", ""],
      ["import", "import", "pick_import_hint", "#1D9E75", ""],
      ["audio", "audio", "pick_audio_hint", "#EF9F27", ""],
    ];
    const chips = ["all", "favorites", "user", "generated", "pack"]
      .map((c) => `<button class="small ${this.filter === c ? "on" : ""}" data-filter="${c}">${escapeHtml(t(c === "all" ? "all" : c === "favorites" ? "favorites" : `category_${c}`))}</button>`)
      .join("");
    container.innerHTML = `<div class="picker">
      <div class="picker-head">
        <h2>${escapeHtml(t("pick_title"))}</h2>
        ${
          resume
            ? `<button class="resume" data-back title="${escapeHtml(t("back_to_editor"))}">${svg("pencil", 18)}<span>${escapeHtml(t("resume", { name: resume.name || t("new_name") }))}</span>${resume.dirty ? `<i class="unsaved" title="${escapeHtml(t("unsaved"))}"></i>` : ""}</button>`
            : ""
        }
      </div>
      <div class="tiles">${tiles
        .map(
          ([action, title, hint, color, extra]) =>
            `<button class="tile ${extra}" data-action="${action}" style="--c:${color}"><span class="tile-icon">${svg(action === "new" ? "new" : action, 22)}</span><strong>${escapeHtml(t(title))}</strong><span>${escapeHtml(t(hint))}</span></button>`
        )
        .join("")}</div>
      <div class="picker-tools"><input class="search picker-search" type="search" placeholder="${escapeHtml(t("search"))}" value="${escapeHtml(this.search)}"><div class="chips">${chips}</div></div>
      <div class="picker-grid"></div>
    </div>`;
    container.querySelector(".picker").addEventListener("click", (event) => this.click(event));
    container.querySelector(".picker-search").addEventListener("input", (event) => {
      this.search = event.target.value.trim().toLowerCase();
      this.renderGrid();
    });
    this.renderGrid();
  }

  renderGrid() {
    const grid = this.container?.querySelector(".picker-grid");
    if (!grid) return;
    const t = this.o.t;
    const favorites = this.o.favorites();
    const selected = this.o.selectedId();
    let items = this.o.library();
    if (this.filter === "favorites") items = favorites.map((id) => items.find((item) => item.id === id)).filter(Boolean);
    else if (this.filter !== "all") items = items.filter((item) => item.category === this.filter);
    if (this.search) items = items.filter((item) => item.name.toLowerCase().includes(this.search));
    grid.innerHTML = items.length
      ? items
          .map((item, index) => {
            const color = CATEGORY_COLORS[item.category] || CATEGORY_COLORS.pack;
            const favorite = favorites.includes(item.id);
            return `<div class="pcard ${item.id === selected ? "selected" : ""}" data-open="${escapeHtml(item.id)}" style="--row-color:${color};animation-delay:${Math.min(index, 24) * 15}ms" title="${escapeHtml(item.name)}">
              <div class="thumb-box">${previewSvg(item.preview, { width: 200, height: 64, colors: trackColor })}</div>
              <div class="pname">${escapeHtml(item.name)}</div>
              <div class="pmeta"><span class="dot" style="background:${color}"></span>${escapeHtml(t(`category_${item.category}`))} · ${fmt(item.duration_ms)}</div>
              <button class="pmore" data-more="${escapeHtml(item.id)}" title="${escapeHtml(t("more"))}" aria-label="${escapeHtml(t("more"))}">${svg("more", 20)}</button>
              <button class="pfav ${favorite ? "fav" : ""}" data-fav="${escapeHtml(item.id)}" aria-pressed="${favorite}" title="${escapeHtml(t(favorite ? "unfavorite" : "favorite"))}">${svg(favorite ? "heart" : "heart_outline", 20)}</button>
            </div>`;
          })
          .join("")
      : `<div class="picker-empty">${escapeHtml(t(this.filter === "favorites" ? "favorites_empty" : "nothing_found"))}</div>`;
  }

  async click(event) {
    const el = event.target.closest("[data-back], [data-action], [data-filter], [data-fav], [data-more], [data-open]");
    if (!el) return;
    if (el.dataset.back !== undefined) this.o.onBack?.();
    else if (el.dataset.action) {
      haptic(6);
      this.o.onAction(el.dataset.action);
    } else if (el.dataset.filter) {
      this.filter = el.dataset.filter;
      this.container.querySelectorAll("[data-filter]").forEach((b) => b.classList.toggle("on", b === el));
      this.renderGrid();
    } else if (el.dataset.fav) {
      event.stopPropagation();
      const id = el.dataset.fav;
      const favorite = !this.o.favorites().includes(id);
      haptic(favorite ? [6, 40, 10] : 6);
      // only the heart changes: the grid stays as it is
      const t = this.o.t;
      el.classList.toggle("fav", favorite);
      el.setAttribute("aria-pressed", String(favorite));
      el.title = t(favorite ? "unfavorite" : "favorite");
      el.innerHTML = svg(favorite ? "heart" : "heart_outline", 20);
      el.classList.remove("pop");
      void el.offsetWidth;
      el.classList.add("pop");
      if (this.filter === "favorites" && !favorite) {
        const card = el.closest(".pcard");
        card?.classList.add("leaving");
        setTimeout(() => {
          card?.remove();
          if (!this.container?.querySelector(".pcard")) this.renderGrid();
        }, 260);
      }
      await this.o.onFavorite(id, favorite);
    } else if (el.dataset.more) {
      event.stopPropagation();
      await this.o.onMore?.(el.dataset.more);
      this.renderGrid();
    } else if (el.dataset.open) {
      haptic(6);
      this.o.onOpen(el.dataset.open);
    }
  }
}
