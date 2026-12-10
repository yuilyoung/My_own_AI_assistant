import { describe, expect, it } from "vitest";
import {
  authoredGestures,
  gestureFrameRate,
  sampleGesture,
} from "./authored-gestures";
import { createNarrationMotion, type NarrationInput } from "./narration-motion";

const quiet = { emotion: "neutral", level: 0, armReady: true } as const;

describe("60 fps gesture authoring", () => {
  it("stores a neutral first and last sample for every one-shot gesture", () => {
    expect(gestureFrameRate).toBe(60);
    const endFrames = {
      nod: 52,
      bow: 126,
      greeting: 118,
      point: 140,
      tilt: 94,
    } as const;
    for (const cue of Object.keys(endFrames) as (keyof typeof endFrames)[]) {
      const frames = authoredGestures[cue];
      expect(frames).toHaveLength(endFrames[cue] + 1);
      expect(frames[0]).toEqual(authoredGestures.idle[0]);
      expect(frames.at(-1)).toEqual(frames[0]);
      expect(
        frames.some((frame) =>
          Object.values(frame).some((value) => value !== 0),
        ),
      ).toBe(true);
      expect(sampleGesture(cue, 200)).toEqual(frames.at(-1));
    }
  });

  it("samples reference frames exactly and blends halfway on a faster display", () => {
    const frames = authoredGestures.greeting;
    expect(sampleGesture("greeting", 9 / 30)).toEqual(frames[18]);
    const wrist = sampleGesture("greeting", 18.5 / 60).wrist;
    expect(wrist).toBeCloseTo((frames[18].wrist + frames[19].wrist) / 2, 10);
    expect(wrist).not.toBe(frames[18].wrist);
    expect(frames[19].wrist).not.toBeCloseTo(
      (frames[18].wrist + frames[20].wrist) / 2,
      8,
    );
  });

  it("bows from the head into the torso with a held beat and keeps its arms at rest", () => {
    const frames = authoredGestures.bow;
    expect(frames[18].pitch).toBeGreaterThan(0);
    expect(frames[18].torsoFold).toBe(0);
    expect(frames[12].bowHead).toBeGreaterThan(frames[12].hipHinge * 2);
    expect(frames.findIndex((f) => f.bowHead === 1)).toBe(54);
    expect(frames.findIndex((f) => f.hipHinge === 1)).toBe(50);
    expect(frames[65].bowHead).toBeGreaterThan(frames[65].hipHinge);
    expect(frames[64].torsoFold).toBeGreaterThan(0.5);
    expect(frames.every((frame) => frame.lift === 0)).toBe(true);
    const quietBow: NarrationInput = { ...quiet, gesture: "bow" };
    const motion = createNarrationMotion("isol");
    const held = motion.advance(1.2, quietBow);
    expect(held.headPitch).toBeGreaterThan(15);
    expect(held.torsoPitch).toBeGreaterThan(4);
    expect(held.headY).toBe(0);
    expect(held.armPose).toBe("idle");
  });

  it("extends the pointing index after the reach and counterbalances a tilt", () => {
    const frames = authoredGestures.point;
    expect(frames[6].lift).toBe(0);
    expect(frames[28].lift).toBe(1);
    expect(frames[28].indexCurl).toBeGreaterThan(0.4);
    const held = frames.slice(38, 107);
    expect(
      held.every((f) => f.lift === 1 && f.elbow === 1 && f.indexCurl === 0),
    ).toBe(true);
    expect(held[0].wrist).not.toBe(held.at(-1)!.wrist);
    const attention = createNarrationMotion("isol");
    const pointing = {
      ...quiet,
      gesture: "point",
      emotion: "thoughtful",
    } as const;
    const onset = attention.advance(0.09, pointing);
    expect(onset.armLift).toBe(0);
    expect(onset.gazeX).toBeGreaterThan(0.4);
    expect(attention.advance(1.25, pointing).gazeX).toBeGreaterThan(0.55);
    const motion = createNarrationMotion("hana");
    const tilted = motion.advance(0.75, { ...quiet, gesture: "tilt" });
    expect(tilted.headAngle).toBeLessThan(0);
    expect(tilted.torsoAngle).toBeGreaterThan(0);
  });

  it("spends elapsed time lowering the old arm before starting an interrupted bow", () => {
    const motion = createNarrationMotion("hana");
    motion.advance(0.65, { ...quiet, gesture: "greeting" });
    const bow: NarrationInput = { ...quiet, gesture: "bow" };
    const releasing = motion.advance(0.1, bow);
    expect(releasing.armPose).toBe("greeting");
    expect(releasing.gestureProgress).toBe(0);
    const transitioned = motion.advance(0.9, bow);
    expect(transitioned.armPose).toBe("idle");
    expect(transitioned.gestureProgress).toBeCloseTo(
      (1 - 0.46) / (2.1 * 0.88),
      3,
    );
    expect(motion.advance(5, bow).gestureDone).toBe(true);
  });

  it("advances across missed renders, finishes once, and restarts only on a new cue", () => {
    const request: NarrationInput = {
      ...quiet,
      gesture: "greeting",
      cueToken: 1,
    };
    const realtime = createNarrationMotion("hana");
    const stalled = createNarrationMotion("hana");
    let normal = realtime.advance(0, request);
    for (let i = 0; i < 72; i++) normal = realtime.advance(1 / 120, request);
    const recovered = stalled.advance(0.6, request);
    expect(recovered.gestureProgress).toBeCloseTo(normal.gestureProgress, 9);
    expect(recovered.wristAngle).toBeCloseTo(normal.wristAngle, 8);
    const finished = stalled.advance(240, request);
    expect(finished.gestureDone).toBe(true);
    expect(finished.armPose).toBe("idle");
    expect(stalled.advance(1 / 60, request).gestureProgress).toBe(1);
    const restarted = stalled.advance(1 / 60, { ...request, cueToken: 2 });
    expect(restarted.gestureDone).toBe(false);
    expect(restarted.gestureProgress).toBeLessThan(0.02);
  });
});
