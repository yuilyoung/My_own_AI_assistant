import {
  AnimationClip,
  Bone,
  Group,
  Mesh,
  QuaternionKeyframeTrack,
} from "three";
import { expect, it } from "vitest";
import { bindFullBodyRig } from "./FullBodyRig";

function actor() {
  const root = new Group();
  const arm = new Bone();
  arm.name = "UpperArmR";
  const face = new Mesh();
  face.morphTargetDictionary = { jawOpen: 0, mouthPucker: 1, mouthClose: 2 };
  face.morphTargetInfluences = [0, 0, 0];
  root.add(arm, face);
  const clips = ["idle", "speak", "nod", "wave", "point", "tilt", "bow"].map(
    (name) => {
      const angle = name === "wave" ? 0.8 : 0;
      const rotation = [0, 0, Math.sin(angle / 2), Math.cos(angle / 2)];
      const track = new QuaternionKeyframeTrack(
        "UpperArmR.quaternion",
        [0, 0.3, 0.6],
        [0, 0, 0, 1, ...rotation, 0, 0, 0, 1],
      );
      return new AnimationClip(name, 0.6, [track]);
    },
  );
  return { arm, face, update: bindFullBodyRig(root, clips, "isol") };
}

it("samples the skeletal gesture, returns to rest, and lets a second cue replay it", () => {
  const { update } = actor();
  const wave = (cueToken: number) =>
    update(
      1 / 30,
      { gesture: "greeting", emotion: "happy", level: 0, cueToken },
      false,
    );
  const peak = (token: number) =>
    Math.max(...Array.from({ length: 18 }, () => wave(token).armLift));
  expect(peak(1)).toBeGreaterThan(0.6);
  for (let i = 0; i < 25; i++) wave(1);
  expect(wave(1).armLift).toBe(0);
  expect(peak(2)).toBeGreaterThan(0.6);
});
it("preserves audible Korean mouth shapes at reduced motion and freezes the body", () => {
  const { update, face, arm } = actor();
  const input = {
    gesture: "greeting",
    emotion: "neutral",
    level: 0.8,
  } as const;
  for (let i = 0; i < 12; i++)
    update(1 / 30, { ...input, lipShape: { aperture: 1, round: 0 } }, true);
  expect(face.morphTargetInfluences![0]).toBeGreaterThan(0.4);
  update(1 / 30, { ...input, lipShape: { aperture: 0, round: 0 } }, true);
  expect(face.morphTargetInfluences![0]).toBe(0);
  expect(face.morphTargetInfluences![2]).toBeGreaterThan(0);
  expect(arm.quaternion.w).toBe(1);
  update(1 / 30, { ...input, level: 0 }, true);
  expect(face.morphTargetInfluences).toEqual([0, 0, 0]);
});
