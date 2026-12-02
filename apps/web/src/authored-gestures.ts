import type { MotionCue } from "./avatar-motion";

/** Frame zero is the rest pose. Frame numbers in the authored tracks are at 30 fps. */
export const gestureFrameRate = 30;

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
    for (let i = 1; i < keys.length; i++) {
      const [fromFrame, from] = keys[i - 1];
      const [toFrame, to] = keys[i];
      for (let frame = fromFrame; frame <= toFrame; frame++) {
        const t = (frame - fromFrame) / (toFrame - fromFrame);
        const eased = t * t * (3 - 2 * t);
        samples[frame][channel] = from + (to - from) * eased;
      }
    }
  }
  return samples;
}

// Wrist and elbow turn are in degrees. Other channels are weights mapped
// onto each character's own head, torso and arm geometry by the shared solver.
export const authoredGestures = {
  idle: [rest],
  nod: author(26, {
    pitch: [
      [0, 0],
      [3, -0.26],
      [4, -0.26],
      [7, 0],
      [11, 1],
      [12, 1],
      [19, 0],
      [21, -0.16],
      [26, 0],
    ],
  }),
  bow: author(63, {
    // Frontal painted rigs use the projected hip and skull separately. The eyes
    // lower first, the pelvis loads, the chest rests low, then the spine unfolds.
    hipHinge: [
      [0, 0],
      [3, 0],
      [8, 0.12],
      [15, 0.56],
      [21, 0.9],
      [25, 1],
      [32, 1],
      [42, 0.79],
      [52, 0.34],
      [59, 0.055],
      [63, 0],
    ],
    bowHead: [
      [0, 0],
      [2, 0.03],
      [7, 0.22],
      [13, 0.57],
      [20, 0.94],
      [24, 1],
      // Keep looking down for a few frames while the shoulders begin to rise.
      [35, 1],
      [44, 0.84],
      [55, 0.39],
      [62, 0.035],
      [63, 0],
    ],
    bowWeight: [
      [0, 0],
      [5, 0.41],
      [13, 0.77],
      [23, 1],
      [35, 1],
      [44, 0.85],
      [55, 0.31],
      [63, 0],
    ],
    bowGaze: [
      [0, 0],
      [4, 0.83],
      [8, 1],
      [34, 1],
      [45, 0.74],
      [54, 0.14],
      [59, 0],
      [63, 0],
    ],
    pitch: [
      [0, 0],
      [3, -0.1],
      [5, -0.1],
      [7, 0],
      [24, 1.22],
      [35, 1.22],
      [53, 0.08],
      [59, -0.04],
      [63, 0],
    ],
    torsoFold: [
      [0, 0],
      [9, 0],
      [28, 1],
      [38, 1],
      [58, 0.03],
      [63, 0],
    ],
  }),
  tilt: author(47, {
    lean: [
      [0, 0],
      [5, -0.1],
      [6, -0.1],
      [10, 0],
      [18, 1],
      [29, 1],
      [47, 0],
    ],
  }),
  greeting: author(59, {
    pitch: [
      [0, 0],
      [1, 0],
      [8, -0.12],
      [10, -0.12],
      [16, 0],
      [25, 0.65],
      [31, 0.65],
      [49, 0],
    ],
    lift: [
      [0, 0],
      [1, 0],
      [14, 1],
      [42, 1],
      [59, 0],
    ],
    shoulder: [
      [0, 0],
      [11, 1],
      [16, 1],
      [32, 0],
    ],
    elbow: [
      [0, 0],
      [2, 0],
      [16, 1],
      [42, 1],
      [58, 0],
    ],
    closeElbow: [
      [0, 0],
      [20, 1],
      [41, 1],
      [58, 0],
    ],
    elbowTurn: [
      [0, 0],
      [11, -2.4],
      [12, -2.4],
      [22, 2],
      [23, 2],
      [33, -1.4],
      [34, -1.4],
      [42, 0.6],
      [51, 0],
    ],
    wrist: [
      [0, 0],
      [5, 0],
      [13, -12],
      [14, -12],
      [25, 10],
      [26, 10],
      [35, -7],
      [36, -7],
      [45, 3],
      [46, 3],
      [54, 0],
    ],
    palmOpen: [
      [0, 0],
      [11, 0],
      [17, 1],
      [37, 1],
      [48, 0],
    ],
    closePalmOpen: [
      [0, 0],
      [12, 0],
      [21, 1],
      [37, 1],
      [48, 0],
    ],
  }),
  point: author(55, {
    // The eyes move on the cue. The hand arrives with the index still flexed.
    lift: [
      [0, 0],
      [3, 0],
      [14, 1],
      [40, 1],
      [55, 0],
    ],
    shoulder: [
      [0, 0],
      [10, 1],
      [15, 1],
      [30, 0],
    ],
    elbow: [
      [0, 0],
      [3, 0],
      [15, 1],
      [40, 1],
      [54, 0],
    ],
    elbowTurn: [
      [0, 0],
      [10, 0],
      [20, -2.8],
      [32, -2.8],
      [47, 0],
    ],
    wrist: [
      [0, 0],
      [6, 3],
      [7, 3],
      [17, -8],
      [30, -8],
      [52, 0],
    ],
    indexCurl: [
      [0, 0],
      [6, 0.65],
      [13, 0.65],
      [19, 0],
      [38, 0],
      [45, 0.42],
      [55, 0],
    ],
  }),
} satisfies Record<MotionCue, GestureFrame[]>;

/** Interpolate authored samples at the current playback time. One-shots hold their last pose. */
export function sampleGesture(
  cue: MotionCue,
  seconds: number,
  out = { ...rest },
): GestureFrame {
  const frames = authoredGestures[cue];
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
