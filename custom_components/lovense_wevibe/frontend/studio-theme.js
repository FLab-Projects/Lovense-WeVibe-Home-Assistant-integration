// Look and feel, per browser: accent colours, haptic ticks, calm motion.
// Saved in localStorage, so every person (and every tablet) keeps their own.

const KEY = "lovense_wevibe.studio.theme";

export const PRESETS = [
  { id: "lilac", a: "#7F77DD", b: "#D4537E" },
  { id: "sunset", a: "#F08A4B", b: "#E0457B" },
  { id: "ocean", a: "#3A8DDE", b: "#2BB3A3" },
  { id: "mint", a: "#2BB38A", b: "#8BC34A" },
  { id: "cherry", a: "#C2185B", b: "#7B1FA2" },
  { id: "gold", a: "#E0A526", b: "#E0613B" },
  { id: "night", a: "#5C6BC0", b: "#26324F" },
  { id: "mono", a: "#8A8F98", b: "#4A4F58" },
];

const DEFAULTS = { preset: "lilac", a: PRESETS[0].a, b: PRESETS[0].b, haptics: true, calm: false };

export function loadTheme() {
  try {
    return { ...DEFAULTS, ...JSON.parse(localStorage.getItem(KEY) || "{}") };
  } catch {
    return { ...DEFAULTS };
  }
}

export function saveTheme(theme) {
  try {
    localStorage.setItem(KEY, JSON.stringify(theme));
  } catch {
    /* private mode: lasts this visit */
  }
  window.dispatchEvent(new CustomEvent("lovense-theme-changed", { detail: theme }));
}

/** Put the theme on an element (a shadow host): CSS variables and classes. */
export function applyTheme(host, theme = loadTheme()) {
  host.style.setProperty("--accent-a", theme.a);
  host.style.setProperty("--accent-b", theme.b);
  host.classList.toggle("calm", !!theme.calm);
}

/** A short tick on phones that can (Android); silent elsewhere and when off. */
export function haptic(pattern = 8) {
  const theme = loadTheme();
  if (!theme.haptics || !navigator.vibrate) return;
  try {
    navigator.vibrate(pattern);
  } catch {
    /* not allowed before the first touch */
  }
}

export const THEME_STYLE = `
.swatches { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin: 8px 0 4px; }
.swatch { display: flex; flex-direction: column; align-items: center; gap: 6px; height: auto; padding: 10px 4px; border-radius: 16px; border: 2px solid transparent; background: transparent; font-size: 12px; color: var(--secondary-text-color); }
.swatch i { width: 44px; height: 44px; border-radius: 50%; background: linear-gradient(135deg, var(--a), var(--b)); box-shadow: 0 4px 14px color-mix(in srgb, var(--b) 35%, transparent); transition: transform .3s var(--spring); }
.swatch:hover i { transform: scale(1.08); }
.swatch.on { border-color: var(--a); color: var(--primary-text-color); }
.custom-colors { display: flex; gap: 16px; align-items: center; flex-wrap: wrap; margin: 4px 0; }
.custom-colors label { display: inline-flex; align-items: center; gap: 8px; }
.dialog .custom-colors input[type=color] { width: 52px; height: 36px; padding: 3px; border-radius: 12px; cursor: pointer; background: var(--card-background-color); }
.dialog label.check { display: flex; align-items: center; gap: 8px; margin-top: 12px; cursor: pointer; }
`;

/** Dialog body; returns {html, bind(dialog)}. Changes apply live. */
export function themeForm(t, host, onChange) {
  const theme = loadTheme();
  const html = `
    <div class="swatches">${PRESETS.map(
      (preset) =>
        `<button class="swatch ${theme.preset === preset.id ? "on" : ""}" data-preset="${preset.id}" style="--a:${preset.a};--b:${preset.b}"><i></i>${t(`theme_${preset.id}`)}</button>`
    ).join("")}</div>
    <label class="field">${t("theme_custom")}</label>
    <div class="custom-colors">
      <label><input type="color" class="color-a" value="${theme.a}"> 1</label>
      <label><input type="color" class="color-b" value="${theme.b}"> 2</label>
    </div>
    ${navigator.vibrate ? `<label class="check"><input type="checkbox" class="haptics" ${theme.haptics ? "checked" : ""}>${t("theme_haptics")}</label>` : ""}
    <label class="check"><input type="checkbox" class="calm" ${theme.calm ? "checked" : ""}>${t("theme_calm")}</label>`;
  const bind = (dialog) => {
    const update = (patch) => {
      Object.assign(theme, patch);
      saveTheme(theme);
      applyTheme(host, theme);
      dialog.querySelector(".color-a").value = theme.a;
      dialog.querySelector(".color-b").value = theme.b;
      dialog.querySelectorAll(".swatch").forEach((swatch) => swatch.classList.toggle("on", swatch.dataset.preset === theme.preset));
      onChange?.(theme);
    };
    dialog.querySelector(".swatches").addEventListener("click", (event) => {
      const swatch = event.target.closest("[data-preset]");
      if (!swatch) return;
      const preset = PRESETS.find((p) => p.id === swatch.dataset.preset);
      haptic();
      update({ preset: preset.id, a: preset.a, b: preset.b });
    });
    dialog.querySelector(".color-a").addEventListener("input", (event) => update({ preset: "custom", a: event.target.value }));
    dialog.querySelector(".color-b").addEventListener("input", (event) => update({ preset: "custom", b: event.target.value }));
    dialog.querySelector(".haptics")?.addEventListener("change", (event) => update({ haptics: event.target.checked }));
    dialog.querySelector(".calm").addEventListener("change", (event) => update({ calm: event.target.checked }));
  };
  return { html, bind };
}

/** A small SVG of a pattern's thumbnail (library summary "preview"). */
export function previewSvg(preview, { width = 64, height = 24, colors, signed = (track) => track.startsWith("rotate") } = {}) {
  if (!preview) return `<svg class="thumb" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"></svg>`;
  const alphabet = "0123456789abcdefghijklmnopqrstuv";
  const tracks = Object.entries(preview).sort(([a], [b]) => (a === "vibrate" ? 1 : b === "vibrate" ? -1 : 0));
  const paths = tracks
    .map(([track, line]) => {
      const step = width / Math.max(1, line.length - 1);
      let d = "";
      for (let i = 0; i < line.length; i++) {
        let v = alphabet.indexOf(line[i]) / 31;
        if (signed(track)) v = Math.abs(v * 2 - 1); // speed either way
        const y = height - 2 - v * (height - 4);
        d += `${i ? "L" : "M"}${(i * step).toFixed(1)} ${y.toFixed(1)}`;
      }
      const lead = track === "vibrate";
      return `<path d="${d}" fill="none" stroke="${colors(track)}" stroke-width="${lead ? 1.8 : 1.2}" stroke-linejoin="round" opacity="${lead ? 1 : 0.55}"/>`;
    })
    .join("");
  return `<svg class="thumb" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" preserveAspectRatio="none" aria-hidden="true">${paths}</svg>`;
}
