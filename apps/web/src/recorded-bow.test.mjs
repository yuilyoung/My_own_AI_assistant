import { describe, expect, it } from "vitest";
import { importBow } from "../../../scripts/import-nizima-bow.mjs";
import { sampleGesture } from "./authored-gestures";
import { createNarrationMotion } from "./narration-motion";
import { recordedBowFor } from "./recorded-bow";

const axes = {
  head: { id: "HeadPitch", excursion: -20 },
  body: { id: "TorsoPitch", excursion: 8 },
};
const linear = {
  Version: 3,
  Meta: { Duration: 1 },
  Curves: [
    {
      Target: "Parameter",
      Id: "HeadPitch",
      Segments: [0, 5, 0, 0.25, -15, 0, 0.75, 5, 0, 1, 5],
    },
    {
      Target: "Parameter",
      Id: "TorsoPitch",
      Segments: [0, -2, 0, 0.25, -2, 0, 0.55, 6, 0, 0.8, -2, 0, 1, -2],
    },
    { Target: "Model", Id: "TorsoPitch", Segments: [0, 1, 0, 1, 1] },
    { Target: "Parameter", Id: "IgnoreMe", Segments: [0, 42, 0, 1, 42] },
  ],
};
const bow = { level: 0, emotion: "neutral", gesture: "bow", armReady: true };

describe("native bow authoring from explicitly calibrated motion3 curves", () => {
  it("keeps signed neutral offsets, original elapsed time and independent peaks on only the selected painted actor", () => {
    const take = importBow(linear, axes);
    expect(Object.keys(take)).toEqual(["fps", "bowHead", "hipHinge"]);
    expect(take.bowHead).toHaveLength(61);
    expect(take.bowHead[15]).toBe(1);
    expect(take.hipHinge[15]).toBe(0);
    expect(take.hipHinge[33]).toBe(1);
    const files = { "./recorded-bows/hana.json": take };
    expect(recordedBowFor("isol", files)).toBeUndefined();
    const native = recordedBowFor("hana", files);
    expect(native[15]).toEqual({
      ...sampleGesture("bow", 2.1 / 4),
      bowHead: 1,
      hipHinge: 0,
    });
    const actor = createNarrationMotion("hana", 1, native);
    const defaultActor = createNarrationMotion("hana");
    const pose = actor.advance(0.25, bow);
    expect(pose.gestureProgress).toBeCloseTo(0.25, 8);
    expect(pose.bowHead).toBeGreaterThan(30);
    expect(pose.bowHinge).toBe(0);
    expect(defaultActor.advance(0.25, bow).bowHinge).toBeGreaterThan(0);
    expect(actor.advance(0.3, bow).bowHinge).toBeGreaterThan(24);
    expect(actor.advance(0.45 + 1 / 120, bow).gestureDone).toBe(true);
    expect(defaultActor.advance(0.75, bow).gestureDone).toBe(false);
  });

  it("reads restricted and time-weighted Beziers, step and inverse-step keys on the trim clock", () => {
    const curves = globalThis.structuredClone(linear);
    // The Bezier reaches half its y excursion at t=0.2, with asymmetric x handles.
    curves.Curves[0].Segments = [
      0, 5, 1, 0.05, 5, 0.15, -15, 1, -15, 0, 1.1, 5,
    ];
    curves.Curves[1].Segments = [0, -2, 2, 0.5, 6, 3, 0.9, 2, 0, 1.1, -2];
    curves.Meta.Duration = 1.1;
    const free = importBow(curves, axes);
    expect(free.bowHead[12]).toBeCloseTo(0.5, 6);
    expect(free.hipHinge[29]).toBe(0);
    expect(free.hipHinge[30]).toBe(0.5);
    // Crossed x handles inside the segment still give a monotonic time curve.
    curves.Curves[0].Segments[3] = 0.9;
    curves.Curves[0].Segments[5] = 0.1;
    expect(importBow(curves, axes).bowHead[30]).toBeCloseTo(0.5, 6);
    curves.Meta.AreBeziersRestricted = true;
    expect(importBow(curves, axes).bowHead[12]).toBeCloseTo(0.104, 6);
    // The rising head passes the trimmed starting angle just before 1.1 s.
    const cropped = importBow(curves, { ...axes, from: 0.1, to: 1.0972 });
    expect(cropped.bowHead[0]).toBe(0);
    expect(cropped.bowHead[1]).toBeLessThan(0.02);
    expect(cropped.bowHead).toHaveLength(61);
  });

  it("reports missing or duplicated axes, wrong polarity and an interrupted return", () => {
    expect(() =>
      importBow(linear, { ...axes, head: { ...axes.head, id: "Missing" } }),
    ).toThrow(/Missing/);
    expect(() => importBow(linear, { ...axes, head: axes.body })).toThrow(
      /서로 다른/,
    );
    expect(() =>
      importBow(linear, { ...axes, head: { ...axes.head, excursion: 20 } }),
    ).toThrow(/부호/);
    expect(() => importBow(linear, { ...axes, to: 0.55 })).toThrow(/중립/);
    expect(() => importBow(linear, { ...axes, to: 2 })).toThrow(/구간/);
  });

  it.each([
    [0, 6, "HeadPitch"],
    [1, -3, "TorsoPitch"],
  ])(
    "rejects a take that overshoots neutral on axis %i",
    (index, endValue, axis) => {
      const motion = globalThis.structuredClone(linear);
      const keys = motion.Curves[index].Segments;
      keys[keys.length - 1] = endValue;
      expect(() => importBow(motion, axes)).toThrow(
        new RegExp(axis + ".*중립"),
      );
    },
  );
});
