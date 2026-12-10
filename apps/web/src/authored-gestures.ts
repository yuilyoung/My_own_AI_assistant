import type { MotionCue } from "./avatar-motion";

/** Frame zero is the rest pose. Frame numbers in the authored tracks are at 60 fps. */
export const gestureFrameRate = 60;

const rest = {
  pitch: 0,
  torsoFold: 0,
  hipHinge: 0,
  bowHead: 0,
  bowWeight: 0,
  bowGaze: 0,
  lean: 0,
  lift: 0,
  shoulder: 0,
  elbow: 0,
  closeElbow: 0,
  elbowTurn: 0,
  wrist: 0,
  palmOpen: 0,
  closePalmOpen: 0,
  indexCurl: 0,
};

type GestureFrame = typeof rest;
type Channel = keyof GestureFrame;
type Keys = readonly (readonly [frame: number, value: number])[];
const channels = Object.keys(rest) as Channel[];

function author(lastFrame: number, tracks: Partial<Record<Channel, Keys>>) {
  const samples = Array.from({ length: lastFrame + 1 }, () => ({ ...rest }));
  for (const channel of channels) {
    const keys = tracks[channel];
    if (!keys) continue;
    // A crossing key carries velocity. Holds and reversals come to rest.
    const slopes = keys.slice(1).map(([frame, value], i) => {
      const [previous, start] = keys[i];
      return (value - start) / (frame - previous);
    });
    const tangent = (index: number) => {
      const left = slopes[index - 1] ?? 0;
      const right = slopes[index] ?? 0;
      return left * right > 0 ? (2 * left * right) / (left + right) : 0;
    };
    for (let i = 1; i < keys.length; i++) {
      const [fromFrame, from] = keys[i - 1];
      const [toFrame, to] = keys[i];
      const span = toFrame - fromFrame;
      const startVelocity = tangent(i - 1) * span;
      const endVelocity = tangent(i) * span;
      for (let frame = fromFrame; frame <= toFrame; frame++) {
        const t = (frame - fromFrame) / span;
        const remaining = 1 - t;
        samples[frame][channel] =
          from +
          (to - from) * t * t * (3 - 2 * t) +
          t * remaining * (remaining * startVelocity - t * endVelocity);
      }
    }
  }
  return samples;
}

// Wrist and elbow turn are in degrees. Other channels are weights mapped
// onto each character's own head, torso and arm geometry by the shared solver.
export const authoredGestures = {
  idle: [rest],
  nod: author(52, {
    pitch: [
      [0, 0],
      [6, -0.26],
      [8, -0.26],
      [14, 0],
      [22, 1],
      [24, 1],
      [38, 0],
      [42, -0.16],
      [52, 0],
    ],
  }),
  bow: author(126, {
    // Frontal painted rigs use the projected hip and skull separately. The eyes
    // lower first, the pelvis loads, the chest rests low, then the spine unfolds.
    hipHinge: [
      [0, 0],
      [6, 0],
      [16, 0.12],
      [30, 0.56],
      [42, 0.9],
      [50, 1],
      [56, 0.996],
      [65, 0.947],
      [84, 0.74],
      [104, 0.31],
      [118, 0.048],
      [126, 0],
    ],
    bowHead: [
      [0, 0],
      [4, 0.03],
      [12, 0.23],
      [24, 0.57],
      [39, 0.89],
      [49, 0.985],
      [54, 1],
      // Keep looking down for a few frames while the shoulders begin to rise.
      [62, 0.998],
      [70, 0.978],
      [88, 0.84],
      [110, 0.36],
      [124, 0.025],
      [126, 0],
    ],
    bowWeight: [
      [0, 0],
      [10, 0.41],
      [26, 0.77],
      [46, 1],
      [70, 1],
      [88, 0.85],
      [110, 0.31],
      [126, 0],
    ],
    bowGaze: [
      [0, 0],
      [8, 0.83],
      [16, 1],
      [68, 1],
      [90, 0.74],
      [108, 0.14],
      [118, 0],
      [126, 0],
    ],
    pitch: [
      [0, 0],
      [6, -0.1],
      [10, -0.1],
      [14, 0],
      [48, 1.22],
      [70, 1.22],
      [106, 0.08],
      [118, -0.04],
      [126, 0],
    ],
    torsoFold: [
      [0, 0],
      [18, 0],
      [56, 1],
      [76, 1],
      [116, 0.03],
      [126, 0],
    ],
  }),
  tilt: author(94, {
    lean: [
      [0, 0],
      // Eye-line roll, measured relative to the shoulders in the seated take.
      [8, -0.04],
      [15, 0.84],
      [23, 0.96],
      [31, 0.92],
      [38, 1],
      [46, 0.48],
      [53, 0.05],
      [65, 0],
      [94, 0],
    ],
  }),
  greeting: author(118, {
    pitch: [
      [0, 0],
      [2, 0],
      [16, -0.12],
      [20, -0.12],
      [32, 0],
      [50, 0.65],
      [62, 0.65],
      [98, 0],
    ],
    lift: [
      [0, 0],
      [2, 0],
      [28, 1],
      [84, 1],
      [118, 0],
    ],
    shoulder: [
      [0, 0],
      [22, 1],
      [32, 1],
      [64, 0],
    ],
    elbow: [
      [0, 0],
      [4, 0],
      [32, 1],
      [84, 1],
      [116, 0],
    ],
    closeElbow: [
      [0, 0],
      [40, 1],
      [82, 1],
      [116, 0],
    ],
    elbowTurn: [
      [0, 0],
      [22, -2.4],
      [24, -2.4],
      [44, 2],
      [46, 2],
      [66, -1.4],
      [68, -1.4],
      [84, 0.6],
      [102, 0],
    ],
    wrist: [
      [0, 0],
      [10, 0],
      [26, -12],
      [28, -12],
      [50, 10],
      [52, 10],
      [70, -7],
      [72, -7],
      [90, 3],
      [92, 3],
      [108, 0],
    ],
    palmOpen: [
      [0, 0],
      [22, 0],
      [34, 1],
      [74, 1],
      [96, 0],
    ],
    closePalmOpen: [
      [0, 0],
      [24, 0],
      [42, 1],
      [74, 1],
      [96, 0],
    ],
  }),
  point: author(140, {
    // The eyes move on the cue. The hand arrives with the index still flexed.
    lift: [
      [0, 0],
      [6, 0],
      [28, 1],
      [110, 1],
      [140, 0],
    ],
    shoulder: [
      [0, 0],
      [20, 1],
      [30, 1],
      [60, 0],
    ],
    elbow: [
      [0, 0],
      [6, 0],
      [30, 1],
      [110, 1],
      [138, 0],
    ],
    elbowTurn: [
      [0, 0],
      [20, 0],
      [40, -2.8],
      [76, -0.7],
      [100, -1.3],
      [124, 0],
    ],
    wrist: [
      [0, 0],
      [12, 3],
      [14, 3],
      [34, -8],
      [76, -6.5],
      [96, -7.2],
      [134, 0],
    ],
    indexCurl: [
      [0, 0],
      [12, 0.65],
      [26, 0.65],
      [38, 0],
      [106, 0],
      [120, 0.42],
      [140, 0],
    ],
  }),
} satisfies Record<MotionCue, GestureFrame[]>;

/** Interpolate authored samples at the current playback time. One-shots hold their last pose. */
export function sampleGesture(
  cue: MotionCue,
  seconds: number,
  out = { ...rest },
  frames = authoredGestures[cue],
): GestureFrame {
  const last = frames.length - 1;
  const frame = Math.max(0, Math.min(last, seconds * gestureFrameRate));
  const index = Math.floor(frame);
  const a = frames[index];
  const b = frames[Math.min(index + 1, last)];
  const fraction = frame - index;
  for (const channel of channels)
    out[channel] = a[channel] + (b[channel] - a[channel]) * fraction;
  return out;
}
