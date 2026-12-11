import type { AvatarCharacter } from "./avatar-cast";
import type { ExpressionCue, MotionCue } from "./avatar-motion";

import {
  authoredGestures,
  gestureFrameRate,
  sampleGesture,
} from "./authored-gestures";
import type { LipShape } from "./korean-lips";

export type NarrationInput = {
  level: number;
  brightness?: number;
  lipShape?: LipShape;
  emotion: ExpressionCue;
  gesture: MotionCue;
  cueToken?: unknown;
  armReady?: boolean;
  /** Temporary attention target in stage space: left/top -1, right/bottom +1. */
  focus?: { x: number; y: number };
};

type Arm = "idle" | "point" | "greeting";

export type NarrationPose = {
  level: number;
  brightness: number;
  accent: number;
  breath: number;
  blink: number;
  gazeX: number;
  gazeY: number;
  headX: number;
  headY: number;
  headAngle: number;
  headPitch: number;
  headYaw: number;
  neckAngle: number;
  torsoX: number;
  torsoY: number;
  torsoAngle: number;
  torsoPitch: number;
  /** Independent sagittal angles and weight shift for the painted standing rig. */
  bowHinge: number;
  bowHead: number;
  bowWeight: number;
  bowGaze: number;
  fringeAngle: number;
  hairAngle: number;
  lockLeftAngle: number;
  lockRightAngle: number;
  accessoryAngle: number;
  /** Fraction of the painted brow's local speech travel, independent of its expression. */
  browLift: number;
  gestureProgress: number;
  gestureDone: boolean;
  armPose: Arm;
  armLift: number;
  upperArmAngle: number;
  elbowOpen: number;
  elbowAngle: number;
  wristAngle: number;
  palmYaw: number;
  fingerCurl: number;
  fingerSplay: number;
};

const profiles = {
  seorin: {
    strength: 0.93,
    tempo: 1.02,
    tilt: -4.5,
    hinge: 33,
    bow: 16.8,
    seed: 17,
  },
  hana: {
    strength: 1.13,
    tempo: 0.88,
    tilt: -6.4,
    hinge: 31,
    bow: 18.4,
    seed: 47,
  },
  isol: {
    strength: 0.83,
    tempo: 1.14,
    tilt: 4.9,
    hinge: 34,
    bow: 15.2,
    seed: 79,
  },
};
const expressionGaze: Record<ExpressionCue, readonly [number, number]> = {
  neutral: [0, 0],
  happy: [0.23, -0.1],
  curious: [0.75, -0.3],
  thoughtful: [-0.68, -0.45],
  concerned: [-0.39, 0.22],
  surprised: [0.1, -0.3],
};
const step = 1 / 120;

function clamp(value: number, low: number, high: number) {
  return Math.min(high, Math.max(low, value));
}
function unit(value: number | undefined, fallback = 0) {
  return value !== undefined && Number.isFinite(value)
    ? clamp(value, 0, 1)
    : fallback;
}
function ease(value: number) {
  const x = clamp(value, 0, 1);
  return x * x * (3 - 2 * x);
}
function follow(
  value: number,
  target: number,
  seconds: number,
  elapsed = step,
) {
  return value + (target - value) * -Math.expm1(-elapsed / seconds);
}

// A single rise and fall, with an optional held pose between the two shoulders.
function beat(
  t: number,
  start: number,
  peak: number,
  hold: number,
  end: number,
) {
  return (
    ease((t - start) / (peak - start)) * (1 - ease((t - hold) / (end - hold)))
  );
}

class Spring {
  value = 0;
  velocity = 0;
  constructor(
    private readonly frequency: number,
    private readonly damping: number,
  ) {}
  advance(target: number) {
    const force = this.frequency * this.frequency * (target - this.value);
    this.velocity +=
      (force - 2 * this.damping * this.frequency * this.velocity) * step;
    this.value += this.velocity * step;
    return this.value;
  }
}

function randomSource(seed: number) {
  let state = seed >>> 0;
  return () => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    return state / 4294967296;
  };
}

/** Deterministic, fixed-step motion in 360-unit stage coordinates and degrees. */
export function createNarrationMotion(
  character: AvatarCharacter,
  seed = 1,
  recordedBow?: typeof authoredGestures.bow,
) {
  const { strength, tempo, tilt, hinge, bow, seed: salt } = profiles[character];
  const random = randomSource((Number.isFinite(seed) ? seed : 1) + salt * 977);
  const pose: NarrationPose = {
    level: 0,
    brightness: 0.5,
    accent: 0,
    breath: 0,
    blink: 0,
    gazeX: 0,
    gazeY: 0,
    headX: 0,
    headY: 0,
    headAngle: 0,
    headPitch: 0,
    headYaw: 0,
    neckAngle: 0,
    torsoX: 0,
    torsoY: 0,
    torsoAngle: 0,
    torsoPitch: 0,
    bowHinge: 0,
    bowHead: 0,
    bowWeight: 0,
    bowGaze: 0,
    fringeAngle: 0,
    hairAngle: 0,
    lockLeftAngle: 0,
    lockRightAngle: 0,
    accessoryAngle: 0,
    browLift: 0,
    gestureProgress: 0,
    gestureDone: true,
    armPose: "idle",
    armLift: 0,
    upperArmAngle: 0,
    elbowOpen: 0,
    elbowAngle: 0,
    wristAngle: 0,
    palmYaw: 0,
    fingerCurl: 0,
    fingerSplay: 0,
  };
  const head = new Spring(12 / tempo, 0.81),
    headX = new Spring(10 / tempo, 0.88);
  const headY = new Spring(13 / tempo, 0.81),
    torso = new Spring(5.2 / tempo, 0.91);
  const neck = new Spring(8.8 / tempo, 0.95);
  const headPitch = new Spring(18 / tempo, 0.86);
  const headYaw = new Spring(12 / tempo, 0.9);
  const torsoPitch = new Spring(7.7 / tempo, 0.92);
  const torsoX = new Spring(5.4 / tempo, 0.94);
  const fringe = new Spring(19, 0.77),
    rearHair = new Spring(6.8, 0.65);
  const leftLock = new Spring(9.2, 0.66),
    rightLock = new Spring(12.2, 0.72);
  const jewelry = new Spring(15, 0.38);

  let remainder = 0,
    slowLevel = 0,
    accentCooldown = 0;
  // Seorin accents the beginning of a phrase. Short gaps between syllables
  // keep the gate closed, even as the mouth and head articulate new attacks.
  const phrasePause = 0.6;
  const browDuration = 0.54;
  let quietTime = 0;
  let phraseReady = true;
  let browTime = browDuration;
  let breathPhase = 0,
    breathPeriod = (3.7 + random()) * tempo;
  let nextGlance = (1 + random() * 1.6) * tempo,
    gazeTargetX = 0,
    gazeTargetY = 0;
  let lookAway = true;
  let nextBlink = (1.7 + random() * 2) * tempo,
    blinkTime = -1;
  let token: unknown,
    gesture: MotionCue = "idle",
    emotion: ExpressionCue = "neutral";
  let gestureTime = 0;
  const targets = sampleGesture("idle", 0);
  let neckAttachment = 0;
  let tiltSupport = 0;
  let release: {
    arm: Arm;
    lift: number;
    wrist: number;
    upper: number;
    elbowOpen: number;
    elbowAngle: number;
    palmYaw: number;
    fingerCurl: number;
    fingerSplay: number;
    time: number;
  } | null = null;

  function acceptCue(input: NarrationInput) {
    const changed =
      gesture !== input.gesture || !Object.is(token, input.cueToken);
    if (changed) {
      if (!release && pose.armPose !== "idle" && pose.armLift > 0.001) {
        release = {
          arm: pose.armPose,
          lift: pose.armLift,
          wrist: pose.wristAngle,
          upper: pose.upperArmAngle,
          elbowOpen: pose.elbowOpen,
          elbowAngle: pose.elbowAngle,
          palmYaw: pose.palmYaw,
          fingerCurl: pose.fingerCurl,
          fingerSplay: pose.fingerSplay,
          time: 0,
        };
      }
      token = input.cueToken;
      gesture = input.gesture;
      gestureTime = 0;
      sampleGesture(gesture, 0, targets);
      pose.gestureProgress = 0;
      pose.gestureDone = gesture === "idle" && !release;
    }
    if (changed || emotion !== input.emotion) {
      emotion = input.emotion;
      [gazeTargetX, gazeTargetY] = expressionGaze[emotion];
      nextGlance = (1.1 + random() * 1.4) * tempo;
      lookAway = true;
    }
  }

  function advanceFace(
    volume: number,
    brightness: number,
    focus?: NarrationInput["focus"],
  ) {
    const previous = pose.level;
    pose.level = follow(previous, volume, volume > previous ? 0.047 : 0.084);
    if (volume === 0 && pose.level < 0.001) pose.level = 0;
    pose.brightness = follow(
      pose.brightness,
      volume > 0.015 ? brightness : 0.5,
      0.065,
    );
    slowLevel = follow(slowLevel, pose.level, 0.38);
    const rise = (pose.level - previous) / step;
    accentCooldown -= step;
    pose.accent *= Math.exp(-step / 0.17);
    // A rising syllable must clear the recent baseline before the next head beat.
    if (accentCooldown <= 0 && rise > 0.85 && pose.level - slowLevel > 0.065) {
      pose.accent = clamp(0.28 + 0.11 * rise, 0, 1);
      accentCooldown = 0.32 * tempo;
    }
    if (character === "seorin") {
      quietTime = volume <= 0.025 ? Math.min(phrasePause, quietTime + step) : 0;
      if (quietTime >= phrasePause) phraseReady = true;
      if (phraseReady && volume >= 0.075) {
        phraseReady = false;
        browTime = 0;
      }
      browTime = Math.min(browDuration, browTime + step);
      pose.browLift = beat(browTime, 0, 0.15, 0.2, browDuration);
    } else {
      pose.browLift = unit(pose.accent * 0.9 * strength + pose.level * 0.125);
    }

    nextGlance -= step;
    if (nextGlance <= 0) {
      const [x, y] = expressionGaze[emotion];
      const offset = lookAway
        ? (random() < 0.5 ? -1 : 1) * (0.25 + random() * 0.43)
        : 0;
      gazeTargetX = clamp(x * 0.65 + offset, -1, 1);
      gazeTargetY = y * 0.65 + (lookAway ? (random() - 0.5) * 0.55 : 0);
      nextGlance =
        (lookAway ? 0.55 + random() * 0.95 : 1.8 + random() * 2.3) * tempo;
      lookAway = !lookAway;
    }
    // All three painted index fingers address screen right. Acquire their
    // target before the elbow rises, then look back as the hand releases.
    const pointing = gesture === "point" && pose.gestureProgress < 0.85;
    const actingX = pointing ? 0.69 + 0.08 * gazeTargetX : gazeTargetX;
    pose.gazeX = follow(
      pose.gazeX,
      (focus ? clamp(focus.x, -1, 1) : actingX) * (1 - pose.bowGaze),
      0.04,
    );
    pose.gazeY = follow(
      pose.gazeY,
      (focus ? clamp(focus.y, -1, 1) : gazeTargetY) * (1 - pose.bowGaze) +
        0.9 * pose.bowGaze,
      0.05,
    );

    if (blinkTime < 0) {
      nextBlink -= step;
      if (nextBlink <= 0) blinkTime = 0;
    }
    if (blinkTime >= 0) {
      blinkTime += step;
      pose.blink = beat(blinkTime, 0, 0.062, 0.086, 0.205);
      if (blinkTime >= 0.205) {
        blinkTime = -1;
        nextBlink =
          random() < 0.1
            ? 0.14 + random() * 0.12
            : (2.6 + random() * 3.4) * tempo;
      }
    }

    breathPhase += step / breathPeriod;
    if (breathPhase >= 1) {
      breathPhase -= 1;
      breathPeriod = (3.7 + random() * 1.2) * tempo;
    }
    pose.breath = Math.sin(breathPhase * Math.PI * 2) * (1 - 0.35 * pose.level);
  }

  function advanceGesture(armReady: boolean, elapsed = step) {
    if (release) {
      const releaseLength = 0.23 + 0.23 * release.lift;
      const remaining = releaseLength - release.time;
      release.time += Math.min(elapsed, remaining);
      const weight = 1 - ease(release.time / releaseLength);
      pose.armLift = release.lift * weight;
      pose.wristAngle = release.wrist * weight;
      pose.upperArmAngle = release.upper * weight;
      pose.elbowOpen = release.elbowOpen * weight;
      pose.elbowAngle = release.elbowAngle * weight;
      pose.palmYaw = release.palmYaw * weight;
      pose.fingerCurl = release.fingerCurl * weight;
      pose.fingerSplay = release.fingerSplay * weight;
      pose.armPose = weight > 0 ? release.arm : "idle";
      if (elapsed < remaining) return;
      elapsed -= remaining;
      release = null;
    }
    const arm =
      gesture === "greeting" || gesture === "point" ? gesture : "idle";
    const recorded = gesture === "bow" ? recordedBow : undefined;
    const frames = recorded ?? authoredGestures[gesture];
    const playbackTempo = recorded ? 1 : tempo;
    const length = ((frames.length - 1) / gestureFrameRate) * playbackTempo;
    if (length && (arm === "idle" || armReady))
      gestureTime = Math.min(length, gestureTime + elapsed);
    const t = length ? gestureTime / length : 0;
    sampleGesture(gesture, gestureTime / playbackTempo, targets, frames);
    pose.gestureProgress = t;
    pose.gestureDone = gesture === "idle" || t >= 1;
    pose.armPose = armReady && t < 1 ? arm : "idle";
    if (pose.armPose === "idle") {
      pose.armLift = 0;
      pose.upperArmAngle = 0;
      pose.elbowOpen = 0;
      pose.elbowAngle = 0;
      pose.wristAngle = 0;
      pose.palmYaw = 0;
      pose.fingerCurl = 0;
      pose.fingerSplay = 0;
      return;
    }
    const wave = arm === "greeting";
    const { lift, shoulder, wrist } = targets;
    pose.armLift = lift;
    const closeWave = wave && character === "isol";
    // The tucked Isol pose has its own elbow and palm spacing in the same clip.
    pose.upperArmAngle =
      (wave ? 1.6 + 2.4 * shoulder : -2.4 - shoulder) * lift * strength;
    pose.elbowOpen = closeWave ? targets.closeElbow : targets.elbow;
    pose.elbowAngle = targets.elbowTurn * lift * strength;
    pose.wristAngle = wrist * lift * strength;
    const openPalm = closeWave ? targets.closePalmOpen : targets.palmOpen;
    pose.palmYaw = follow(
      pose.palmYaw,
      wave ? lift * (14 + 33 * (1 - openPalm) + 1.8 * Math.max(0, wrist)) : 0,
      0.075,
      elapsed,
    );
    pose.fingerCurl = follow(
      pose.fingerCurl,
      wave ? lift * (0.96 - 0.8 * openPalm) : targets.indexCurl,
      0.045,
      elapsed,
    );
    pose.fingerSplay = follow(
      pose.fingerSplay,
      wave ? pose.wristAngle * 0.23 : 0,
      0.045,
      elapsed,
    );
  }

  function advanceBody() {
    // A short filter also eases an interrupted bow into the next gesture.
    const interrupted = gesture !== "bow";
    pose.bowHinge = follow(
      pose.bowHinge,
      targets.hipHinge * hinge,
      interrupted ? 0.14 : 0.032,
    );
    pose.bowHead = follow(
      pose.bowHead,
      targets.bowHead * (hinge + 8),
      interrupted ? 0.12 : 0.025,
    );
    pose.bowWeight = follow(
      pose.bowWeight,
      targets.bowWeight,
      interrupted ? 0.14 : 0.042,
    );
    pose.bowGaze = follow(
      pose.bowGaze,
      targets.bowGaze,
      interrupted ? 0.09 : 0.025,
    );
    const lean = targets.lean;
    const nod = gesture === "nod" ? targets.pitch : 0;
    const armLean = pose.armLift * (pose.armPose === "point" ? -1.6 : 0.9);
    const greeting = pose.armPose === "greeting";
    const turn = head.advance(
      pose.gazeX * 2.6 + lean * tilt + armLean + pose.accent * 0.95 * strength,
    );
    pose.neckAngle = neck.advance(turn * 0.23);
    pose.headAngle = turn - pose.neckAngle;
    // A greeting tilts the head around its painted neck attachment. A
    // separate translation would slide the head away from the costume.
    const bowing = gesture === "bow" && !pose.gestureDone;
    neckAttachment = clamp(
      neckAttachment + (greeting || bowing ? step : -step) / 0.16,
      0,
      1,
    );
    const slide = 1 - ease(neckAttachment);
    pose.headX =
      slide * headX.advance(pose.gazeX * 1.45 + lean * 0.65 + armLean * 0.35);
    pose.headY =
      slide *
      headY.advance(
        pose.gazeY * 1.6 + nod * 4.1 * strength - pose.accent * 1.1 * strength,
      );
    pose.headPitch = headPitch.advance(
      targets.pitch * bow + pose.accent * 1.35,
    );
    pose.headYaw = headYaw.advance(
      pose.gazeX * 17 + lean * Math.sign(tilt) * 4 + armLean,
    );
    pose.torsoPitch = torsoPitch.advance(
      pose.headPitch * 0.36 + targets.torsoFold * bow * 0.38,
    );
    pose.torsoX = torsoX.advance(pose.headYaw * 0.14 + armLean * 1.1);
    // The supporting shoulder takes weight after the head initiates a tilt.
    tiltSupport = follow(
      tiltSupport,
      gesture === "tilt" && !pose.gestureDone ? 1 : 0,
      0.12 * tempo,
    );
    pose.torsoAngle = torso.advance(
      turn * (0.32 - tiltSupport * 0.68) + armLean * 0.18,
    );
    pose.torsoY =
      -pose.breath * 0.8 + pose.headY * 0.17 + pose.torsoPitch * 0.2;
    // Each child follows the moving attachment. The difference between the
    // sprung and driven angle is a local rotation, with opposite initial travel.
    const anchor = turn + pose.headX * 0.55 + pose.bowHead * 0.085;
    const left = anchor + pose.headY * 0.48;
    const right = anchor - pose.headY * 0.48;
    pose.fringeAngle = fringe.advance(anchor) - anchor;
    pose.hairAngle = rearHair.advance(anchor) - anchor;
    pose.lockLeftAngle = leftLock.advance(left) - left;
    pose.lockRightAngle = rightLock.advance(right) - right;
    pose.accessoryAngle = jewelry.advance(right * 1.35) - right * 1.35;
  }

  return {
    advance(dtSeconds: number, input: NarrationInput): NarrationPose {
      acceptCue(input);
      const elapsed = Number.isFinite(dtSeconds) ? Math.max(0, dtSeconds) : 0;
      // Seek the one-shot to wall time after a long stall, then integrate only
      // the recent second of secondary springs. Never schedule a backlog of renders.
      const dt = Math.min(elapsed, 1);
      if (elapsed > dt) advanceGesture(input.armReady === true, elapsed - dt);
      remainder += dt;
      const ticks = Math.floor(remainder / step + 1e-9);
      remainder -= ticks * step;
      const volume = unit(input.level);
      const brightness = unit(input.brightness, 0.5);
      const focus =
        input.focus &&
        Number.isFinite(input.focus.x) &&
        Number.isFinite(input.focus.y)
          ? input.focus
          : undefined;
      for (let i = 0; i < ticks; i++) {
        advanceFace(volume, brightness, focus);
        advanceGesture(input.armReady === true);
        advanceBody();
      }
      return { ...pose };
    },
  };
}
