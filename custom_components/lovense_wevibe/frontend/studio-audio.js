// Audio -> pattern: the loudness envelope of a track becomes an intensity
// track. Everything happens in the browser; the audio is never uploaded.

import { framesFromValues, MAX_DURATION_MS } from "./studio-model.js";

export const ENVELOPE_STEP_MS = 100;

/** Decode an audio file into an RMS envelope (one value per 100 ms, 0..1). */
export async function decodeEnvelope(file) {
  const AudioContextClass = window.AudioContext || window.webkitAudioContext;
  const context = new AudioContextClass();
  try {
    const buffer = await context.decodeAudioData(await file.arrayBuffer());
    const window_ = Math.max(1, Math.round((buffer.sampleRate * ENVELOPE_STEP_MS) / 1000));
    const steps = Math.min(
      Math.ceil(buffer.length / window_),
      Math.floor(MAX_DURATION_MS / ENVELOPE_STEP_MS)
    );
    const envelope = new Float32Array(steps);
    const channels = Array.from({ length: buffer.numberOfChannels }, (_, c) => buffer.getChannelData(c));
    for (let step = 0; step < steps; step++) {
      const start = step * window_;
      const end = Math.min(buffer.length, start + window_);
      let sum = 0;
      for (const data of channels) {
        for (let index = start; index < end; index++) sum += data[index] * data[index];
      }
      envelope[step] = Math.sqrt(sum / Math.max(1, (end - start) * channels.length));
    }
    // normalize to the 95th percentile so a single peak doesn't flatten the rest
    const sorted = Float32Array.from(envelope).sort();
    const reference = sorted[Math.floor(sorted.length * 0.95)] || sorted[sorted.length - 1] || 1;
    for (let step = 0; step < steps; step++) envelope[step] = Math.min(1, envelope[step] / (reference || 1));
    return { envelope, durationMs: steps * ENVELOPE_STEP_MS };
  } finally {
    context.close?.();
  }
}

/**
 * Shape the envelope: `gain` (1 = as is), `floor` (0..1, quieter parts drop
 * to 0 and the rest is rescaled), `smooth` (0..1 low-pass).
 */
export function shapeEnvelope(envelope, { gain = 1, floor = 0.1, smooth = 0.5 }) {
  const values = new Float32Array(envelope.length);
  const alpha = 1 - 0.95 * smooth;
  let current = 0;
  for (let index = 0; index < envelope.length; index++) {
    let value = envelope[index] <= floor ? 0 : (envelope[index] - floor) / (1 - floor);
    value = Math.min(1, value * gain);
    current += (value - current) * alpha;
    values[index] = current;
  }
  return values;
}

export function envelopeToFrames(envelope, options) {
  return framesFromValues(shapeEnvelope(envelope, options), ENVELOPE_STEP_MS, { tolerance: 0.02 });
}
