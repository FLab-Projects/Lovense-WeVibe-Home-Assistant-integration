// Together mode: every chosen toy at once. One orb (and quick buttons) sets
// all of them; a pattern plays on all of them in step (a media_player group
// under the hood: the first toy leads, the others follow). Each person keeps
// their own feel: a card per toy with its overall power and start level —
// the toy's own entities, so the same settings apply everywhere.

import { CATEGORY_COLORS, escapeHtml, trackColor } from "./studio-model.js";
import { haptic, previewSvg } from "./studio-theme.js";
import { Jelly, icon } from "./studio-control.js";
import { openDialog } from "./studio-dialogs.js";

const OFF_KEY = "lovense_wevibe.together.off";
const LEVEL_EVERY_MS = 90; // orb drags: at most ~11 updates a second
const FAVORITE_CHIPS = 8;

const TOGETHER_ICON =
  "M16 17V19H2V17S2 13 9 13 16 17 16 17M12.5 7.5A3.5 3.5 0 1 0 9 11A3.5 3.5 0 0 0 12.5 7.5M15.94 13A5.32 5.32 0 0 1 18 17V19H22V17S22 13.37 15.94 13M15 4A3.39 3.39 0 0 0 13.07 4.59A5 5 0 0 1 13.07 10.41A3.39 3.39 0 0 0 15 11A3.5 3.5 0 0 0 15 4Z";
export const TOGETHER_MODE_ICON = TOGETHER_ICON;

export const TOGETHER_STYLE = `
.tg-hero .hero-text .sub { margin-top: 2px; }
.tg-count { display: inline-flex; align-items: center; gap: 6px; margin-top: 8px; padding: 4px 12px; border-radius: 999px; font-size: 12px; background: color-mix(in srgb, var(--card-background-color) 70%, transparent); }
.tg-play { display: grid; gap: 16px; justify-items: center; text-align: center; }
.tg-now { display: grid; justify-items: center; gap: 12px; width: 100%; }
.tg-now .tg-title { max-width: 100%; }
.tg-now .tg-title small { display: block; color: var(--secondary-text-color); font-size: 12px; }
.tg-now .tg-title strong { display: block; font-size: 20px; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tg-controls { display: inline-flex; align-items: center; justify-content: center; gap: 14px; }
.tg-controls button { width: 44px; height: 44px; padding: 0; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center; }
.tg-controls button.main { width: 56px; height: 56px; border: none; color: white; background: linear-gradient(135deg, var(--accent-a), var(--accent-b)); box-shadow: 0 6px 18px color-mix(in srgb, var(--accent-b) 40%, transparent); }
.tg-controls button svg { pointer-events: none; }
.tg-chips { display: flex; flex-wrap: wrap; justify-content: center; gap: 8px; padding: 2px; max-width: 100%; }
.tg-chip { --row-color: var(--accent-a); flex: none; display: inline-flex; align-items: center; gap: 8px; height: 44px; padding: 0 14px 0 6px; border-radius: 999px; max-width: 240px; }
.tg-chip .thumb { flex: none; width: 48px; height: 30px; border-radius: 999px; background: color-mix(in srgb, var(--row-color) 10%, transparent); }
.tg-chip span { overflow: hidden; text-overflow: ellipsis; }
.tg-chip.on { border-color: var(--row-color); background: color-mix(in srgb, var(--row-color) 12%, var(--card-background-color)); font-weight: 500; }
.tg-chip.more { padding: 0 16px; }
.tg-chip svg { pointer-events: none; }
.tg-people-head { display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; margin: 4px 4px -4px; }
.tg-people-head h3 { margin: 0; font-size: 16px; font-weight: 500; }
.tg-people-head .sub { flex: 1; min-width: 200px; }
.tg-grid { display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); }
.tg-toy { --c: var(--accent-a); display: grid; gap: 12px; transition: opacity .3s, filter .3s; }
.tg-toy.out { opacity: .55; filter: saturate(.35); }
.tg-toy.offline .tg-body { opacity: .5; pointer-events: none; }
.tg-toy-head { display: flex; align-items: center; gap: 10px; }
.tg-toy-head .led { width: 10px; height: 10px; border-radius: 50%; background: #9e9e9e; flex: none; }
.tg-toy.online .tg-toy-head .led { background: #5BD08A; box-shadow: 0 0 0 4px rgba(91, 208, 138, .18); }
.tg-toy-head .name { flex: 1; min-width: 0; font-size: 16px; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tg-toy-head .state { font-size: 12px; color: var(--secondary-text-color); white-space: nowrap; }
.tg-meter { position: relative; height: 8px; border-radius: 999px; background: var(--secondary-background-color); overflow: hidden; }
.tg-meter i { position: absolute; left: 0; top: 0; bottom: 0; width: 0; border-radius: 999px; background: linear-gradient(90deg, var(--accent-a), var(--accent-b)); transition: width .25s var(--ease); }
.tg-meter-label { display: flex; justify-content: space-between; font-size: 12px; color: var(--secondary-text-color); margin-top: -6px; }
.tg-body { display: grid; gap: 8px; }
.tg-body .slider-line { grid-template-columns: 132px minmax(0, 1fr) 48px; }
.tg-pick { display: grid; gap: 4px; max-height: min(55vh, 460px); overflow-y: auto; margin-top: 10px; }
.tg-pick button { --row-color: var(--accent-a); display: flex; align-items: center; gap: 10px; height: 48px; border-radius: 14px; text-align: left; justify-content: flex-start; padding: 0 10px; }
.tg-pick button .thumb { flex: none; width: 56px; height: 30px; border-radius: 10px; background: color-mix(in srgb, var(--row-color) 10%, transparent); }
.tg-pick button span { flex: 1; overflow: hidden; text-overflow: ellipsis; }
.tg-pick button small { color: var(--secondary-text-color); }
.tg-pick-search { width: 100%; height: 42px; border-radius: 999px; padding: 0 16px; }
.tg-empty { padding: 28px 16px; text-align: center; color: var(--secondary-text-color); line-height: 1.6; }
@media (max-width: 640px) {
  .tg-grid { grid-template-columns: minmax(0, 1fr); }
  .tg-body .slider-line { grid-template-columns: 104px minmax(0, 1fr) 44px; }
  .tg-chips { flex-wrap: nowrap; justify-content: flex-start; overflow-x: auto; scrollbar-width: none; width: 100%; }
}
`;

const fmt = (ms) => {
  const s = Math.round((ms || 0) / 1000);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
};

function readOff() {
  try {
    return new Set(JSON.parse(localStorage.getItem(OFF_KEY) || "[]"));
  } catch {
    return new Set();
  }
}

export class Together {
  /**
   * options: { t, ws(type, data), hass() -> hass, toys() -> [{device_id, name, connected}],
   *            library() -> summaries, favorites() -> ids,
   *            fail(err), toast(text), dialogRoot() -> shadow root }
   */
  constructor(options) {
    this.o = options;
    this.t = options.t;
    this.maps = {};
    this.off = readOff();
    this.container = null;
    this.share = undefined; // while the orb is held
    this.sentAt = 0;
    this.pending = null;
    this.dragging = new Set();
  }

  /** Whether any entity of any toy changed (Home Assistant sends every state change). */
  touched(previous, next) {
    if (!previous) return true;
    return Object.values(this.maps).some((map) =>
      Object.values(map?.entities || {}).some((id) => previous.states[id] !== next.states[id])
    );
  }

  st(id) {
    return id ? this.o.hass()?.states?.[id] : undefined;
  }

  /** Every toy this studio knows, with its map once loaded. */
  toys() {
    return this.o.toys().map((toy) => ({ ...toy, map: this.maps[toy.device_id] || null }));
  }

  online(toy) {
    const state = this.st(toy.map?.entities?.connected)?.state;
    return state ? state === "on" : !!toy.connected;
  }

  /** The chosen toys that are connected: these play. */
  playing() {
    return this.toys().filter((toy) => !this.off.has(toy.device_id) && this.online(toy));
  }

  async render(container) {
    this.container = container;
    const missing = this.o.toys().filter((toy) => !this.maps[toy.device_id]);
    if (missing.length) {
      await Promise.all(
        missing.map(async (toy) => {
          try {
            this.maps[toy.device_id] = await this.o.ws("toy", { device_id: toy.device_id });
          } catch (err) {
            console.warn("Pattern Studio: toy", err);
          }
        })
      );
      if (this.container !== container) return;
    }
    const t = this.t;
    const toys = this.toys();
    if (!toys.length) {
      container.innerHTML = `<div class="ctl"><div class="card"><div class="tg-empty">${escapeHtml(t("no_toys_hint"))}</div></div></div>`;
      return;
    }
    container.innerHTML = `<div class="ctl tg">
      <div class="card hero tg-hero">
        <div class="orb-wrap" title="${escapeHtml(t("orb_hint"))}"><div class="orb"><span class="orb-value"></span></div></div>
        <div class="hero-text">
          <div class="name">${escapeHtml(t("together_title"))}</div>
          <div class="sub">${escapeHtml(t("together_hint"))}</div>
          <span class="tg-count"></span>
        </div>
        <div class="quick">
          ${["off", "soft", "medium", "strong"].map((q) => `<button class="small" data-quick="${q}">${escapeHtml(t(`quick_${q}`))}</button>`).join("")}
        </div>
      </div>
      <div class="card tg-play">
        <div class="tg-now">
          <div class="tg-title"><small>${escapeHtml(t("together_pattern"))}</small><strong data-title></strong></div>
          <span class="tg-controls">
            <button data-act="stop" title="${escapeHtml(t("stop"))}" aria-label="${escapeHtml(t("stop"))}">${icon("stop", 22)}</button>
            <button class="main" data-act="play_pause" aria-label="${escapeHtml(t("play"))}"></button>
            <button data-act="next" title="${escapeHtml(t("next"))}" aria-label="${escapeHtml(t("next"))}">${icon("next", 22)}</button>
          </span>
        </div>
        <div class="tg-chips"></div>
      </div>
      <div class="tg-people-head"><h3>${escapeHtml(t("together_people"))}</h3><span class="sub">${escapeHtml(t("together_people_hint"))}</span></div>
      <div class="tg-grid">${toys.map((toy) => this.toyHtml(toy)).join("")}</div>
    </div>`;
    this.bind(container);
    this.jelly?.destroy();
    this.mountJelly(container.querySelector(".orb-wrap"));
    this.renderChips();
    this.update();
  }

  toyHtml(toy) {
    const t = this.t;
    const entities = toy.map?.entities || {};
    const player = entities.pattern_player;
    const start = entities.start_level;
    const line = (label, hint, input, value) =>
      `<div class="slider-line"><span class="lbl">${escapeHtml(t(label))}<small>${escapeHtml(t(hint))}</small></span>${input}<span class="value" ${value}></span></div>`;
    return `<div class="card tg-toy" data-toy="${escapeHtml(toy.device_id)}">
      <div class="tg-toy-head">
        <span class="led"></span><span class="name">${escapeHtml(toy.name)}</span><span class="state"></span>
        <input type="checkbox" data-include="${escapeHtml(toy.device_id)}" ${this.off.has(toy.device_id) ? "" : "checked"} aria-label="${escapeHtml(t("together_include"))}" title="${escapeHtml(t("together_include"))}">
      </div>
      <div class="tg-meter"><i></i></div>
      <div class="tg-meter-label"><span>${escapeHtml(t("together_felt"))}</span><span class="felt"></span></div>
      <div class="tg-body">
        ${player ? line("together_power", "together_power_hint", `<input class="rng" type="range" min="0" max="100" step="5" data-power="${escapeHtml(player)}" aria-label="${escapeHtml(t("together_power"))}">`, `data-power-value="${escapeHtml(player)}"`) : ""}
        ${start ? line("together_start", "together_start_hint", `<input class="rng" type="range" min="0" max="50" step="5" data-start="${escapeHtml(start)}" aria-label="${escapeHtml(t("together_start"))}">`, `data-start-value="${escapeHtml(start)}"`) : ""}
      </div>
    </div>`;
  }

  /** Pattern chips: the favourites first, then «All patterns…». */
  renderChips() {
    const box = this.container?.querySelector(".tg-chips");
    if (!box) return;
    const t = this.t;
    const library = this.o.library();
    const favorites = this.o.favorites().map((id) => library.find((item) => item.id === id)).filter(Boolean);
    const picks = (favorites.length ? favorites : library.filter((item) => item.category !== "pack")).slice(0, FAVORITE_CHIPS);
    const current = this.leaderState()?.attributes?.media_content_id;
    box.innerHTML =
      (favorites.length > 1
        ? `<button class="tg-chip more" data-play-favorites>${icon("heart", 18)}${escapeHtml(t("together_all_favorites"))}</button>`
        : "") +
      picks
        .map((item) => {
          const color = CATEGORY_COLORS[item.category] || CATEGORY_COLORS.pack;
          return `<button class="tg-chip ${item.id === current ? "on" : ""}" data-play="${escapeHtml(item.id)}" style="--row-color:${color}" title="${escapeHtml(item.name)}">${previewSvg(item.preview, { width: 48, height: 30, colors: trackColor })}<span>${escapeHtml(item.name)}</span></button>`;
        })
        .join("") +
      `<button class="tg-chip more" data-pick>${icon("grid", 18)}${escapeHtml(t("together_more"))}</button>`;
  }

  /** The state the group shows: the first playing toy's player (members show the leader's). */
  leaderState() {
    for (const toy of this.playing()) {
      const state = this.st(toy.map?.entities?.pattern_player);
      if (state) return state;
    }
    return null;
  }

  bind(container) {
    this.listeners?.abort();
    this.listeners = new AbortController();
    const signal = this.listeners.signal;
    container.addEventListener(
      "input",
      (event) => {
        const input = event.target;
        if (!input.classList.contains("rng")) return;
        this.dragging.add(input);
        this.paint(input);
      },
      { signal }
    );
    container.addEventListener(
      "change",
      async (event) => {
        const input = event.target;
        if (input.dataset.include) {
          if (input.checked) this.off.delete(input.dataset.include);
          else this.off.add(input.dataset.include);
          try {
            localStorage.setItem(OFF_KEY, JSON.stringify([...this.off]));
          } catch {
            /* private mode: for this visit */
          }
          haptic(6);
          this.update();
          // regroup what is playing: out leaves it, in joins it
          const removed = input.checked ? [] : [input.dataset.include];
          this.o.ws("together/members", { device_ids: this.ids(), removed }).catch((err) => this.o.fail(err));
          return;
        }
        try {
          if (input.dataset.power) {
            await this.call("media_player", "volume_set", { entity_id: input.dataset.power, volume_level: Number(input.value) / 100 });
          } else if (input.dataset.start) {
            await this.call("number", "set_value", { entity_id: input.dataset.start, value: Number(input.value) });
          }
        } finally {
          setTimeout(() => this.dragging.delete(input), 400);
        }
      },
      { signal }
    );
    container.addEventListener(
      "click",
      async (event) => {
        const el = event.target.closest("[data-quick], [data-act], [data-play], [data-pick], [data-play-favorites]");
        if (!el) return;
        if (el.dataset.quick) {
          const share = { off: 0, soft: 0.25, medium: 0.5, strong: 1 }[el.dataset.quick];
          haptic(share ? [4, 30, 8] : 8);
          this.jelly?.poke(share > this.currentShare() ? 1 : -1);
          this.setLevel(share, true);
        } else if (el.dataset.act) {
          this.media(el.dataset.act);
        } else if (el.dataset.play) {
          haptic(6);
          this.play([el.dataset.play]);
        } else if (el.dataset.playFavorites !== undefined) {
          haptic(6);
          this.play(this.o.favorites(), this.t("favorites"));
        } else if (el.dataset.pick !== undefined) {
          this.pickDialog();
        }
      },
      { signal }
    );
  }

  call(domain, service, data) {
    return this.o
      .hass()
      .callService(domain, service, data)
      .catch((err) => this.o.fail(err));
  }

  ids() {
    return this.playing().map((toy) => toy.device_id);
  }

  async play(ids, name) {
    const device_ids = this.ids();
    if (!device_ids.length) {
      this.o.toast(this.t("together_none"));
      return;
    }
    try {
      await this.o.ws("together/play", { device_ids, ids, ...(name ? { name } : {}) });
    } catch (err) {
      this.o.fail(err);
    }
  }

  async media(action) {
    const state = this.leaderState();
    const device_ids = this.ids();
    if (action === "stop") {
      if (device_ids.length) await this.o.ws("together/stop", { device_ids }).catch((err) => this.o.fail(err));
      return;
    }
    if (!state) return;
    const entity_id = state.entity_id;
    if (action === "next") this.call("media_player", "media_next_track", { entity_id });
    else if (state.state === "playing" || state.state === "paused") this.call("media_player", "media_play_pause", { entity_id });
    else {
      // nothing on yet: the first chip plays
      const first = this.container?.querySelector("[data-play]")?.dataset.play;
      if (first) this.play([first]);
    }
  }

  /** One level for everyone; drags are throttled, the last value always goes out. */
  setLevel(share, final = false) {
    const device_ids = this.ids();
    if (!device_ids.length) return;
    const send = () => {
      this.sentAt = performance.now();
      this.pending = null;
      this.o.ws("together/level", { device_ids, share }).catch((err) => this.o.fail(err));
    };
    clearTimeout(this.pendingTimer);
    const wait = LEVEL_EVERY_MS - (performance.now() - this.sentAt);
    if (final || wait <= 0) send();
    else this.pendingTimer = setTimeout(send, wait);
  }

  mountJelly(wrap) {
    if (!wrap) return;
    let start = 0;
    let lastTick = -1;
    this.jelly = new Jelly(wrap, {
      onStart: () => {
        start = this.currentShare();
        haptic(6);
      },
      onDrag: (dy) => {
        const share = Math.max(0, Math.min(1, start - dy / 160));
        this.share = share;
        const tick = Math.round(share * 10);
        if (tick !== lastTick) {
          lastTick = tick;
          haptic(4);
        }
        wrap.querySelector(".orb-value").textContent = `${Math.round(share * 100)}%`;
        this.setLevel(share);
      },
      onEnd: (tapped) => {
        if (!tapped && this.share !== undefined) this.setLevel(this.share, true);
        setTimeout(() => (this.share = undefined), 400);
      },
    });
  }

  /** The strongest requested share among the playing toys (0..1). */
  currentShare() {
    let best = 0;
    for (const toy of this.playing()) best = Math.max(best, this.toyShare(toy));
    return best;
  }

  toyShare(toy) {
    let best = 0;
    for (const output of toy.map?.outputs || []) {
      const state = this.st(output.level);
      if (!state) continue;
      const max = Number(state.attributes?.max) || output.range[1] || 1;
      best = Math.max(best, Math.abs(Number(state.state) || 0) / max);
    }
    return best;
  }

  paint(input) {
    input.style.setProperty("--fill", `${((Number(input.value) - Number(input.min)) / (Number(input.max) - Number(input.min) || 1)) * 100}%`);
    const card = input.closest(".tg-toy");
    const key = input.dataset.power ? "power-value" : "start-value";
    const label = card?.querySelector(`[data-${key}]`);
    if (label) label.textContent = `${Math.round(Number(input.value))}%`;
  }

  update() {
    const root = this.container;
    if (!root?.isConnected || !root.querySelector(".tg")) return;
    const t = this.t;
    const playing = this.playing();
    const all = this.toys();
    root.querySelector(".tg-count").textContent = t("together_count", { on: playing.length, all: all.length });
    // the orb shows the strongest toy
    const level = this.currentShare();
    const orb = root.querySelector(".orb");
    orb.style.setProperty("--level", level.toFixed(2));
    orb.classList.toggle("on", level > 0);
    if (this.share === undefined) orb.querySelector(".orb-value").textContent = `${Math.round(level * 100)}%`;

    const state = this.leaderState();
    const active = state && (state.state === "playing" || state.state === "paused");
    root.querySelector("[data-title]").textContent = active && state.attributes.media_title ? state.attributes.media_title : t("nothing_playing");
    const main = root.querySelector('[data-act="play_pause"]');
    const name = state?.state === "playing" ? "pause" : "play";
    if (main.dataset.icon !== name) {
      main.dataset.icon = name;
      main.innerHTML = icon(name, 28);
    }
    const current = state?.attributes?.media_content_id;
    root.querySelectorAll(".tg-chip[data-play]").forEach((chip) => chip.classList.toggle("on", active && chip.dataset.play === current));

    for (const toy of all) {
      const card = root.querySelector(`.tg-toy[data-toy="${CSS.escape(toy.device_id)}"]`);
      if (!card) continue;
      const online = this.online(toy);
      const included = !this.off.has(toy.device_id);
      card.classList.toggle("online", online);
      card.classList.toggle("offline", !online);
      card.classList.toggle("out", !included);
      const entities = toy.map?.entities || {};
      const battery = Number(this.st(entities.battery)?.state);
      card.querySelector(".state").textContent = !online ? t("offline") : Number.isFinite(battery) ? `${Math.round(battery)}%` : "";
      const player = this.st(entities.pattern_player);
      const power = player?.attributes?.volume_level ?? 1;
      // what this person feels: the shared level through their own power
      const felt = included && online ? this.toyShare(toy) * power : 0;
      const grouped = included && online && (player?.attributes?.group_members || []).length > 1 && player?.state === "playing";
      card.querySelector(".tg-meter i").style.width = `${Math.round((grouped ? power : felt) * 100)}%`;
      card.querySelector(".felt").textContent = !included ? t("together_out") : grouped ? t("together_following") : `${Math.round(felt * 100)}%`;
      const powerInput = card.querySelector("[data-power]");
      if (powerInput && !this.dragging.has(powerInput)) {
        powerInput.value = Math.round(power * 100);
        this.paint(powerInput);
      }
      const startInput = card.querySelector("[data-start]");
      const start = this.st(entities.start_level);
      if (startInput && start && !this.dragging.has(startInput)) {
        startInput.value = Number(start.state) || 0;
        this.paint(startInput);
      }
      const include = card.querySelector("[data-include]");
      if (include) include.checked = included;
    }
  }

  async pickDialog() {
    const t = this.t;
    const library = this.o.library();
    const row = (item) => {
      const color = CATEGORY_COLORS[item.category] || CATEGORY_COLORS.pack;
      return `<button data-choose="${escapeHtml(item.id)}" style="--row-color:${color}">${previewSvg(item.preview, { width: 56, height: 30, colors: trackColor })}<span>${escapeHtml(item.name)}</span><small>${fmt(item.duration_ms)}</small></button>`;
    };
    const { action } = await openDialog(this.o.dialogRoot(), {
      title: t("together_pick"),
      content: `<input class="tg-pick-search" type="search" placeholder="${escapeHtml(t("search"))}"><div class="tg-pick">${library.map(row).join("")}</div>`,
      actions: [{ id: "cancel", label: t("cancel") }],
      onOpen: (dialog, close) => {
        const list = dialog.querySelector(".tg-pick");
        dialog.querySelector(".tg-pick-search").addEventListener("input", (event) => {
          const query = event.target.value.trim().toLowerCase();
          list.innerHTML = library.filter((item) => item.name.toLowerCase().includes(query)).map(row).join("");
        });
        list.addEventListener("click", (event) => {
          const button = event.target.closest("[data-choose]");
          if (button) close(`play:${button.dataset.choose}`);
        });
      },
    });
    if (action?.startsWith("play:")) this.play([action.slice(5)]);
  }

  destroy() {
    this.listeners?.abort();
    this.jelly?.destroy();
    clearTimeout(this.pendingTimer);
    this.container = null;
  }
}
