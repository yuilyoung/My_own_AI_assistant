import { describe, expect, it } from "vitest";
import { createNarrationMotion, type NarrationInput } from "./narration-motion";

const idle: NarrationInput = {
  level: 0,
  emotion: "neutral",
  gesture: "idle",
};
type Model = ReturnType<typeof createNarrationMotion>;

function sample(
  model: Model,
  seconds: number,
  input: NarrationInput,
  fps = 60,
) {
  let pose = model.advance(0, input);
  for (let i = 0; i < Math.round(seconds * fps); i++) {
    pose = model.advance(1 / fps, input);
  }
  return pose;
}

describe("narrator motion", () => {
  it.each(["hana", "isol", "seorin"] as const)(
    "loads %s's stance, bows at the hips with relaxed arms, and takes longer to straighten",
    (character) => {
      const model = createNarrationMotion(character);
      const frames = Array.from({ length: 100 }, () =>
        model.advance(1 / 30, {
          ...idle,
          gesture: "bow",
          focus: { x: 0.8, y: -0.8 },
        }),
      );
      const hinge = frames.map((frame) => frame.bowHinge);
      const peak = Math.max(...hinge);
      const firstDeep = hinge.findIndex((v) => v > peak * 0.96);
      const lastDeep =
        hinge.length -
        1 -
        [...hinge].reverse().findIndex((v) => v > peak * 0.96);
      expect(peak).toBeGreaterThan(28);
      expect(peak).toBeLessThan(36);
      expect(lastDeep - firstDeep).toBeGreaterThan(4);
      expect(hinge.findIndex((v) => v > 3)).toBeGreaterThan(
        frames.findIndex((p) => p.bowHead > 3),
      );
      const head = frames.map((frame) => frame.bowHead);
      const headPeak = Math.max(...head);
      for (const remaining of [0.5, 0.1]) {
        const waist = hinge.findIndex(
          (angle, i) => i > lastDeep && angle < remaining * peak,
        );
        const skull = head.findIndex(
          (angle, i) => i > lastDeep && angle < remaining * headPeak,
        );
        expect(skull - waist).toBeGreaterThanOrEqual(2);
        expect(skull - waist).toBeLessThanOrEqual(5);
      }
      expect(frames[firstDeep].gazeY).toBeGreaterThan(0.5);
      expect(frames[firstDeep].bowWeight).toBeGreaterThan(0.8);
      expect(frames.every((p) => p.armPose === "idle" && p.armLift === 0)).toBe(
        true,
      );
      expect(
        hinge.length -
          1 -
          [...hinge].reverse().findIndex((v) => v > 2) -
          lastDeep,
      ).toBeGreaterThan(firstDeep - hinge.findIndex((v) => v > 2));
      expect(hinge.at(-1)).toBeLessThan(0.02);
      const waving = model.advance(0.8, {
        ...idle,
        gesture: "greeting",
        armReady: true,
      });
      expect(waving.armLift).toBeGreaterThan(0.5);
      expect(waving.bowHinge).toBeLessThan(0.02);
    },
  );

  it("accents a new attack, lets a sustained vowel settle and articulates the next phrase", () => {
    const model = createNarrationMotion("seorin", 17);
    const sound = { ...idle, level: 0.8, brightness: 0.9 };
    const attack = sample(model, 0.1, sound);
    const held = sample(model, 1.3, sound);
    expect(held.level).toBeCloseTo(0.8, 2);
    expect(attack.accent).toBeGreaterThan(held.accent + 0.2);
    const pause = sample(model, 1, idle);
    expect(pause.level).toBe(0);
    expect(pause.brightness).toBeCloseTo(0.5, 2);
    expect(sample(model, 0.1, sound).accent).toBeGreaterThan(0.2);
  });

  it("gives Seorin one gentle brow lift per phrase through repeated syllables", () => {
    const model = createNarrationMotion("seorin");
    const lifts: number[] = [];
    const accents: number[] = [];
    for (let frame = 0; frame < 180; frame++) {
      const syllable = frame % 18 < 11 ? 0.8 : 0;
      const pose = model.advance(1 / 60, { ...idle, level: syllable });
      lifts.push(pose.browLift);
      accents.push(pose.accent);
    }
    expect(lifts[0]).toBeLessThan(0.1);
    expect(Math.max(...lifts.slice(4, 20))).toBeGreaterThan(0.8);
    expect(Math.max(...accents.slice(60))).toBeGreaterThan(0.6);
    expect(Math.max(...lifts.slice(60))).toBe(0);
    expect(sample(model, 0.8, { ...idle, level: 0.008 }).browLift).toBe(0);
    expect(
      sample(model, 0.16, { ...idle, level: 0.8 }).browLift,
    ).toBeGreaterThan(0.8);
    expect(sample(model, 1, { ...idle, level: 0.8 }).browLift).toBe(0);
  });

  it("moves the eyes before the head and torso, with counter-rotation in the loose hair", () => {
    const model = createNarrationMotion("isol", 31);
    const focus = { ...idle, emotion: "curious" as const, cueToken: {} };
    model.advance(0, idle);
    const first = sample(model, 0.05, focus);
    const following = sample(model, 0.2, focus);
    expect(Math.abs(first.gazeX)).toBeGreaterThan(0.15);
    expect(Math.abs(following.headAngle)).toBeGreaterThan(
      Math.abs(first.headAngle) + 0.1,
    );
    expect(Math.abs(following.torsoAngle)).toBeLessThan(
      Math.abs(following.headAngle),
    );
    expect(following.hairAngle * following.headAngle).toBeLessThan(0);
    expect(Math.abs(following.hairAngle)).toBeGreaterThan(
      Math.abs(following.fringeAngle),
    );
  });

  it.each([30, 60])(
    "lets the supporting shoulder settle after the head during Hana's spoken tilt at %i fps",
    (fps) => {
      const model = createNarrationMotion("hana");
      const rest = sample(model, 0.5, idle, fps);
      const frames = Array.from({ length: Math.ceil(1.12 * fps) }, (_, i) => {
        // The production speech fixture changes volume twice before its first pause.
        const t = i / fps;
        return model.advance(1 / fps, {
          emotion: "curious",
          gesture: "tilt",
          level: t < 0.32 ? 0.24 : t < 0.67 ? 0.08 : 0.38,
        });
      });
      function halfExcursion(key: "headAngle" | "torsoAngle") {
        const distance = frames.map((pose) => Math.abs(pose[key] - rest[key]));
        const peak = Math.max(...distance);
        expect(peak).toBeGreaterThan(0.3);
        return distance.findIndex((value) => value >= peak / 2) / fps;
      }
      expect(
        halfExcursion("torsoAngle") - halfExcursion("headAngle"),
      ).toBeGreaterThan(0.16);
    },
  );

  it("follows a stage target eyes first, then settles back when the pointer leaves", () => {
    const model = createNarrationMotion("seorin", 5);
    const target = { ...idle, focus: { x: 2, y: -2 } };
    const first = model.advance(1 / 60, target);
    expect(first.gazeX).toBeGreaterThan(0.2);
    expect(first.gazeY).toBeLessThan(-0.2);
    expect(Math.abs(first.headAngle)).toBeLessThan(0.05);
    expect(Math.abs(first.torsoAngle)).toBeLessThan(0.01);
    const turning = sample(model, 0.2, target);
    expect(turning.headAngle).toBeGreaterThan(1);
    expect(turning.headYaw).toBeGreaterThan(8);
    expect(Math.abs(turning.torsoX)).toBeLessThan(1);
    expect(turning.hairAngle).toBeLessThan(-0.3);
    const looking = sample(model, 0.55, target);
    expect(looking.gazeX).toBeLessThanOrEqual(1);
    expect(looking.gazeY).toBeGreaterThanOrEqual(-1);
    expect(looking.torsoAngle).toBeGreaterThan(0.4);
    expect(looking.torsoX).toBeGreaterThan(1);
    const left = sample(model, 0.2, idle);
    expect(Math.abs(left.gazeX)).toBeLessThan(0.03);
    expect(left.headAngle).toBeGreaterThan(0.3);
  });

  it("anticipates a nod, holds a tilt, and distinguishes a waving wrist from a pointing one", () => {
    const nod = createNarrationMotion("hana");
    const agree: NarrationInput = { ...idle, gesture: "nod" };
    expect(sample(nod, 0.16, agree).headY).toBeLessThan(-0.25);
    expect(sample(nod, 0.28, agree).headY).toBeGreaterThan(2);
    expect(Math.abs(sample(nod, 0.66, agree).headY)).toBeLessThan(0.1);
    const tilt = createNarrationMotion("hana");
    const lean: NarrationInput = { ...idle, gesture: "tilt" };
    const lowered = sample(tilt, 0.61, lean);
    expect(lowered.headAngle).toBeLessThan(-3);
    expect(Math.abs(lowered.torsoAngle)).toBeLessThan(
      Math.abs(lowered.headAngle) / 2,
    );
    expect(Math.abs(sample(tilt, 0.65, lean).headAngle)).toBeLessThan(1.5);
    const wrist = (gesture: "point" | "greeting") => {
      const model = createNarrationMotion("hana");
      const request = { ...idle, gesture, armReady: true };
      return [0.4, 0.34, 0.27].map(
        (time) => sample(model, time, request).wristAngle,
      );
    };
    const [firstSwing, waveBack, waveOut] = wrist("greeting");
    expect(firstSwing).toBeLessThan(-8);
    expect(waveBack).toBeGreaterThan(5);
    expect(waveOut).toBeLessThan(-4);
    expect(wrist("point").every((angle) => angle < -2)).toBe(true);
  });

  it.each(["hana", "seorin", "isol"] as const)(
    "gives %s a downward bow with a delayed upper-body follow-through",
    (character) => {
      const model = createNarrationMotion(character);
      const frames = Array.from({ length: 120 }, () =>
        model.advance(1 / 60, { ...idle, gesture: "nod" }),
      );
      const head = frames.map((pose) => pose.headPitch);
      const torso = frames.map((pose) => pose.torsoPitch);
      expect(Math.min(...head)).toBeLessThan(-0.4);
      expect(Math.max(...head)).toBeGreaterThan(10);
      expect(Math.max(...torso)).toBeGreaterThan(1);
      expect(torso.indexOf(Math.max(...torso))).toBeGreaterThan(
        head.indexOf(Math.max(...head)) + 3,
      );
      expect(Math.abs(head.at(-1)!)).toBeLessThan(0.1);
      expect(Math.abs(torso.at(-1)!)).toBeLessThan(0.1);
    },
  );

  it.each(["hana", "seorin", "isol"] as const)(
    "keeps %s's head attached during a hand greeting",
    (character) => {
      const model = createNarrationMotion(character);
      const resting = sample(model, 0.8, { ...idle, focus: { x: 1, y: 1 } });
      const request = { ...idle, gesture: "greeting", armReady: true } as const;
      const frames = Array.from({ length: 160 }, (_, frame) =>
        model.advance(1 / 60, {
          ...request,
          level: frame % 24 < 12 ? 0.7 : 0,
        }),
      ).filter((pose) => pose.armPose === "greeting");
      expect(frames.length).toBeGreaterThan(60);
      expect(
        Math.hypot(
          frames[0].headX - resting.headX,
          frames[0].headY - resting.headY,
        ),
      ).toBeLessThan(0.8);
      expect(
        frames
          .slice(12)
          .every(({ headX, headY }) => headX === 0 && headY === 0),
      ).toBe(true);
      const head = frames.map(({ headPitch }) => headPitch);
      const torso = frames.map(({ torsoPitch }) => torsoPitch);
      expect(Math.max(...head)).toBeGreaterThan(4);
      expect(torso.indexOf(Math.max(...torso))).toBeGreaterThan(
        head.indexOf(Math.max(...head)),
      );
    },
  );

  it.each(["hana", "seorin", "isol"] as const)(
    "opens %s's elbow after the lift and lets the fingers trail the palm",
    (character) => {
      const model = createNarrationMotion(character);
      const request = { ...idle, gesture: "greeting", armReady: true } as const;
      const frames = Array.from({ length: 160 }, () =>
        model.advance(1 / 60, request),
      );
      const lifting = frames.find((pose) => pose.armLift > 0.4)!;
      expect(lifting.elbowOpen).toBeLessThan(lifting.armLift - 0.08);
      const wrist = frames.map((pose) => pose.wristAngle);
      const splay = frames.map((pose) => pose.fingerSplay);
      expect(Math.min(...splay)).toBeLessThan(-1);
      expect(splay.indexOf(Math.min(...splay))).toBeGreaterThan(
        wrist.indexOf(Math.min(...wrist)),
      );
      expect(
        Math.max(...frames.map((pose) => pose.fingerCurl)),
      ).toBeGreaterThan(0.2);
      expect(frames.at(-1)).toMatchObject({
        armPose: "idle",
        elbowOpen: 0,
        elbowAngle: 0,
        fingerCurl: 0,
        fingerSplay: 0,
      });
    },
  );

  it("holds an arm gesture for its decoded pose and runs once per cue", () => {
    const model = createNarrationMotion("hana", 9);
    const request: NarrationInput = {
      ...idle,
      gesture: "point",
      cueToken: {},
      armReady: false,
    };
    const waiting = sample(model, 2, request);
    expect(waiting.armPose).toBe("idle");
    expect(waiting.gestureProgress).toBe(0);
    expect(waiting.gestureDone).toBe(false);
    const ready = { ...request, armReady: true };
    const reach = sample(model, 0.65, ready);
    expect(reach.armPose).toBe("point");
    expect(reach.armLift).toBeGreaterThan(0.6);
    expect(Math.abs(reach.wristAngle)).toBeGreaterThan(1);
    const finished = sample(model, 3, ready);
    expect(finished.armPose).toBe("idle");
    expect(finished.armLift).toBe(0);
    expect(finished.gestureDone).toBe(true);
    expect(sample(model, 0.2, ready).gestureDone).toBe(true);
    const next = sample(model, 0.3, { ...ready, cueToken: {} });
    expect(next.armPose).toBe("point");
    expect(next.gestureProgress).toBeLessThan(0.5);
  });

  it("produces the same trajectory at 30 and 120 fps and on replay", () => {
    const run = (fps: number) => {
      const model = createNarrationMotion("hana", 3);
      sample(model, 0.5, idle, fps);
      sample(
        model,
        1.5,
        { ...idle, gesture: "nod", level: 0.65, cueToken: 1 },
        fps,
      );
      return sample(
        model,
        2.5,
        { ...idle, emotion: "thoughtful", cueToken: 2 },
        fps,
      );
    };
    expect(run(30)).toEqual(run(120));
    expect(run(60)).toEqual(run(60));
  });

  it("keeps Isol's lift and release timing from 12 to 60 fps", () => {
    const run = (fps: number) => {
      const model = createNarrationMotion("isol");
      const wave = { ...idle, gesture: "greeting", armReady: true } as const;
      const rising = sample(model, 1 / 3, wave, fps);
      const falling = sample(model, 1 / 6, idle, fps);
      const resting = sample(model, 0.5, idle, fps);
      return { rising, falling, resting };
    };
    const slow = run(12);
    expect(slow).toEqual(run(30));
    expect(slow).toEqual(run(60));
    expect(slow.rising.armPose).toBe("greeting");
    expect(slow.falling.elbowOpen).toBeGreaterThan(0);
    expect(slow.falling.elbowOpen).toBeLessThan(slow.rising.elbowOpen);
    expect(slow.resting).toMatchObject({ armPose: "idle", elbowOpen: 0 });
  });

  it("lowers an interrupted arm before replacing its painted hand", () => {
    const model = createNarrationMotion("seorin", 4);
    const wave = sample(model, 0.5, {
      ...idle,
      gesture: "greeting",
      armReady: true,
    });
    const point: NarrationInput = { ...idle, gesture: "point", armReady: true };
    const releasing = sample(model, 0.1, point);
    expect(releasing.armPose).toBe("greeting");
    expect(releasing.armLift).toBeGreaterThan(0);
    expect(releasing.armLift).toBeLessThan(wave.armLift);
    const easingOut = sample(model, 0.22, point);
    expect(easingOut.armPose).toBe("greeting");
    const replaced = sample(model, 0.26, point);
    expect(replaced.armPose).toBe("point");
  });

  it("schedules blinks at varying intervals and varies gaze timing between characters", () => {
    const events = (character: "hana" | "isol") => {
      const model = createNarrationMotion(character, 41);
      const blinks: number[] = [];
      let closed = false;
      let firstGlance = -1;
      for (let i = 0; i < 60 * 40; i++) {
        const p = model.advance(1 / 60, idle);
        if (p.blink > 0.7 && !closed) blinks.push(i);
        closed = p.blink > 0.7;
        if (firstGlance === -1 && Math.abs(p.gazeX) > 0.1) firstGlance = i;
      }
      return { blinks, firstGlance };
    };
    const lively = events("hana");
    expect(lively.blinks.length).toBeGreaterThanOrEqual(4);
    const gaps = lively.blinks
      .slice(1)
      .map((frame, i) => frame - lively.blinks[i]);
    expect(Math.max(...gaps) - Math.min(...gaps)).toBeGreaterThan(15);
    expect(lively.firstGlance).toBeGreaterThan(0);
    expect(lively.firstGlance).not.toBe(events("isol").firstGlance);
  });

  it("keeps malformed audio and suspended-tab deltas finite and bounded", () => {
    const model = createNarrationMotion("seorin", Number.NaN);
    for (const value of [NaN, Infinity, -Infinity, -10, 500]) {
      const pose = model.advance(value, {
        ...idle,
        level: value,
        brightness: value,
        focus: { x: value, y: value },
      });
      expect(
        Object.values(pose)
          .filter((v) => typeof v === "number")
          .every(Number.isFinite),
      ).toBe(true);
      for (const channel of [
        pose.level,
        pose.brightness,
        pose.blink,
        pose.armLift,
      ]) {
        expect(channel).toBeGreaterThanOrEqual(0);
        expect(channel).toBeLessThanOrEqual(1);
      }
    }
  });
});
