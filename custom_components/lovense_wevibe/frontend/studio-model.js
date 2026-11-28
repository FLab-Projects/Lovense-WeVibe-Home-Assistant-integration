// Pattern helpers for the studio; they mirror pattern_model.py.
//
// The editor keeps frames as objects {t, v, i} (time ms, value, interpolation)
// so a dragged point keeps its identity; toDict/fromDict convert to the
// serialized v2 form [[t, v, interp?], ...].

export const DOMAIN = "lovense_wevibe";
export const TRACK_TYPES = ["vibrate", "rotate", "constrict", "oscillate"];
export const INTERPOLATIONS = ["linear", "ease", "step"];
export const MAX_DURATION_MS = 2 * 60 * 60 * 1000;
export const MAX_KEYFRAMES = 20000;

export const TRACK_COLORS = {
  vibrate: "#7F77DD",
  rotate: "#1D9E75",
  constrict: "#EF9F27",
  oscillate: "#D4537E",
};

export const CATEGORY_COLORS = {
  user: "#7F77DD",
  generated: "#1D9E75",
  pack: "#EF9F27",
};

const SIGNED = new Set(["rotate"]);

export function kindOf(track) {
  return track.split(":")[0];
}

export function isSigned(track) {
  return SIGNED.has(kindOf(track));
}

// second and third motors get colours of their own on the shared chart
const MOTOR_COLORS = ["#7F77DD", "#4FA3E0", "#B07FE0"];

export function trackColor(track) {
  const [kind, index] = track.split(":");
  if (kind === "vibrate" && index) return MOTOR_COLORS[Number(index)] || MOTOR_COLORS[1];
  return TRACK_COLORS[kind] || TRACK_COLORS.vibrate;
}

export function clamp(value, low, high) {
  return Math.min(high, Math.max(low, value));
}

export function round(value, digits = 3) {
  const factor = 10 ** digits;
  return Math.round(value * factor) / factor;
}

export function sample(frames, time) {
  if (!frames.length) return 0;
  if (time <= frames[0].t) return frames[0].v;
  for (let index = 1; index < frames.length; index++) {
    const after = frames[index];
    if (time < after.t) {
      const before = frames[index - 1];
      if (after.i === "step") return before.v;
      const span = after.t - before.t;
      let fraction = span ? (time - before.t) / span : 1;
      if (after.i === "ease") fraction = (1 - Math.cos(Math.PI * fraction)) / 2;
      return before.v + (after.v - before.v) * fraction;
    }
  }
  return frames[frames.length - 1].v;
}

/**
 * sample() for many times in increasing order (drawing a curve): walks the
 * frames once instead of searching from the start for every point, so a long
 * pattern (thousands of keyframes) draws in a blink instead of freezing.
 */
export function sampler(frames) {
  let index = 1;
  let last = -Infinity;
  return (time) => {
    if (!frames.length) return 0;
    if (time < last) index = 1; // went back: start over
    last = time;
    if (time <= frames[0].t) return frames[0].v;
    while (index < frames.length && frames[index].t <= time) index++;
    if (index >= frames.length) return frames[frames.length - 1].v;
    const before = frames[index - 1];
    const after = frames[index];
    if (after.i === "step") return before.v;
    const span = after.t - before.t;
    let fraction = span ? (time - before.t) / span : 1;
    if (after.i === "ease") fraction = (1 - Math.cos(Math.PI * fraction)) / 2;
    return before.v + (after.v - before.v) * fraction;
  };
}

export function duration(draft) {
  let end = 100;
  for (const frames of Object.values(draft.tracks)) {
    if (frames.length) end = Math.max(end, frames[frames.length - 1].t);
  }
  return end;
}

export function keyframeCount(draft) {
  return Object.values(draft.tracks).reduce((sum, frames) => sum + frames.length, 0);
}

export function fromDict(data) {
  const tracks = {};
  for (const [track, frames] of Object.entries(data.tracks || {})) {
    tracks[track] = frames.map((frame) => ({ t: frame[0], v: frame[1], i: frame[2] || "linear" }));
  }
  return {
    name: data.name || "",
    loop: data.loop !== false,
    author: data.author,
    tags: data.tags || [],
    tracks,
  };
}

export function toDict(draft, domain = DOMAIN) {
  const tracks = {};
  for (const [track, frames] of Object.entries(draft.tracks)) {
    tracks[track] = [...frames]
      .sort((a, b) => a.t - b.t)
      .map((f) => (f.i === "linear" ? [Math.round(f.t), round(f.v)] : [Math.round(f.t), round(f.v), f.i]));
  }
  const data = { format: `${domain}.pattern`, version: 2, name: draft.name, loop: draft.loop, tracks };
  if (draft.author) data.author = draft.author;
  if (draft.tags && draft.tags.length) data.tags = draft.tags;
  return data;
}

/** Ramer–Douglas–Peucker on linear frames: keeps the shape within `tolerance`. */
export function simplify(frames, tolerance = 0.01) {
  if (frames.length < 3) return frames.slice();
  const keep = new Uint8Array(frames.length);
  keep[0] = keep[frames.length - 1] = 1;
  const stack = [[0, frames.length - 1]];
  while (stack.length) {
    const [first, last] = stack.pop();
    const start = frames[first];
    const end = frames[last];
    const span = end.t - start.t;
    let worst = 0;
    let worstIndex = -1;
    for (let index = first + 1; index < last; index++) {
      const frame = frames[index];
      const fraction = span ? (frame.t - start.t) / span : 0;
      const error = Math.abs(frame.v - (start.v + (end.v - start.v) * fraction));
      if (error > worst) {
        worst = error;
        worstIndex = index;
      }
    }
    if (worst > tolerance && worstIndex > 0) {
      keep[worstIndex] = 1;
      stack.push([first, worstIndex], [worstIndex, last]);
    }
  }
  return frames.filter((_, index) => keep[index]);
}

/** Evenly spaced values -> simplified linear frames under `maxFrames`. */
export function framesFromValues(values, stepMs, { tolerance = 0.01, maxFrames = MAX_KEYFRAMES } = {}) {
  const raw = Array.from(values, (v, index) => ({ t: index * stepMs, v: round(v), i: "linear" }));
  let result = simplify(raw, tolerance);
  let current = tolerance;
  while (result.length > maxFrames && current < 0.5) {
    current *= 2;
    result = simplify(raw, current);
  }
  return result;
}

/**
 * Change the pattern length.
 * stretch: scale every time; otherwise cut the end or hold the last value.
 */
export function setLength(draft, lengthMs, stretch = false) {
  const target = clamp(Math.round(lengthMs), 100, MAX_DURATION_MS);
  const current = duration(draft);
  for (const [track, frames] of Object.entries(draft.tracks)) {
    if (stretch) {
      const factor = target / current;
      for (const frame of frames) frame.t = Math.round(frame.t * factor);
      continue;
    }
    if (target < current) {
      const value = sample(frames, target);
      const kept = frames.filter((frame) => frame.t <= target);
      if (!kept.length || kept[kept.length - 1].t < target) kept.push({ t: target, v: round(value), i: "linear" });
      draft.tracks[track] = kept;
    } else if (frames.length && frames[frames.length - 1].t < target) {
      frames.push({ t: target, v: frames[frames.length - 1].v, i: "linear" });
    }
  }
  return target;
}

/** Replace the frames of one track between the stroke's first and last time. */
export function applyStroke(frames, stroke, tolerance = 0.02) {
  if (stroke.length < 2) return frames;
  const ordered = [...stroke].sort((a, b) => a.t - b.t);
  const start = ordered[0].t;
  const end = ordered[ordered.length - 1].t;
  const outside = frames.filter((frame) => frame.t < start || frame.t > end);
  const drawn = simplify(
    ordered.map((point) => ({ t: point.t, v: point.v, i: "linear" })),
    tolerance
  );
  return [...outside, ...drawn].sort((a, b) => a.t - b.t);
}

export function escapeHtml(text) {
  return String(text ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}
