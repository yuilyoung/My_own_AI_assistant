// @vitest-environment node
import { Buffer } from "node:buffer";
import { readFile } from "node:fs/promises";
import { URL } from "node:url";
import { expect, it } from "vitest";
import {
  AnimationMixer,
  LoopOnce,
  MathUtils,
  Quaternion,
  Vector3,
} from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

// Decode the production nodes, clip samplers and inverse hierarchies with the
// production loader. Omit surface resources to run FK without a browser/GPU.
async function readSkeleton(id) {
  const file = await readFile(
    new URL("./models3d/" + id + ".glb", import.meta.url),
  );
  const jsonLength = file.readUInt32LE(12);
  const doc = JSON.parse(file.toString("utf8", 20, 20 + jsonLength));
  for (const node of doc.nodes) {
    delete node.mesh;
    delete node.skin;
  }
  for (const k of [
    "materials",
    "meshes",
    "skins",
    "textures",
    "images",
    "samplers",
    "extensionsUsed",
    "extensionsRequired",
  ])
    delete doc[k];
  const header = Buffer.from(JSON.stringify(doc));
  const length = Math.ceil(header.length / 4) * 4;
  const json = Buffer.alloc(length, 0x20);
  header.copy(json);
  const glb = Buffer.concat([
    file.subarray(0, 20),
    json,
    file.subarray(20 + jsonLength),
  ]);
  glb.writeUInt32LE(glb.length, 8);
  glb.writeUInt32LE(length, 12);
  return new GLTFLoader().parseAsync(
    glb.buffer.slice(glb.byteOffset, glb.byteOffset + glb.length),
    "",
  );
}

it.each(["hana", "isol", "seorin", "doyun", "jihu", "hyeonu"])(
  "keeps two feet planted while %s greets from the hips",
  async (id) => {
    const { scene, animations } = await readSkeleton(id);
    const mixer = new AnimationMixer(scene);
    const bow = animations.find((c) => c.name === "bow");
    const action = mixer.clipAction(bow).setLoop(LoopOnce, 1);
    action.clampWhenFinished = true;
    action.play();
    const pos = (n) => scene.getObjectByName(n).getWorldPosition(new Vector3());
    const rot = (n) =>
      scene.getObjectByName(n).getWorldQuaternion(new Quaternion());
    const pitch = () => {
      const v = pos("Neck").sub(pos("Hips"));
      return MathUtils.radToDeg(Math.atan2(v.z, v.y));
    };
    mixer.setTime(0);
    const hips = pos("Hips"),
      hand = pos("HandL"),
      head = rot("HeadBone"),
      pelvis = rot("Hips"),
      rest = pitch();
    const feet = ["FootL", "FootR", "ToeL", "ToeR"];
    const contact = feet.map(pos);
    const tilt = [],
      gaze = [],
      hinge = [];
    for (let frame = 0; frame <= 132; frame++) {
      mixer.setTime(frame / 60);
      tilt.push(pitch() - rest);
      gaze.push(MathUtils.radToDeg(head.angleTo(rot("HeadBone"))));
      hinge.push(MathUtils.radToDeg(pelvis.angleTo(rot("Hips"))));
      feet.forEach((n, i) =>
        expect(pos(n).distanceTo(contact[i])).toBeLessThan(0.0002),
      );
      if (frame === 64) {
        expect(hips.z - pos("Hips").z).toBeGreaterThan(0.03);
        expect(hand.y - pos("HandL").y).toBeGreaterThan(0.065);
        expect(hinge[frame]).toBeGreaterThan(22);
      }
    }
    expect(
      bow.tracks.every(
        (t) =>
          t.times.length === 133 &&
          [...t.times].every((v, i) => Math.abs(v - i / 60) < 1e-6),
      ),
    ).toBe(true);
    expect(gaze[10]).toBeGreaterThan(hinge[10] + 1);
    expect(Math.max(...tilt)).toBeGreaterThan(25);
    expect(Math.max(...tilt)).toBeLessThan(35);
    expect(tilt[68]).toBeCloseTo(tilt[62], 1);
    const releaseFrame = (angles, fraction) =>
      angles.findIndex(
        (degrees, i) => i >= 76 && degrees <= fraction * Math.max(...angles),
      );
    for (const fraction of [0.95, 0.5, 0.1, 0.05]) {
      const lag = releaseFrame(gaze, fraction) - releaseFrame(tilt, fraction);
      expect(lag).toBeGreaterThanOrEqual(4);
      expect(lag).toBeLessThanOrEqual(8);
    }
    expect(tilt[120]).toBeLessThan(1);
    expect(tilt[132]).toBeCloseTo(0, 3);
    expect(gaze[132]).toBeLessThan(0.1);
    expect(
      Math.max(...tilt.slice(1).map((v, i) => Math.abs(v - tilt[i]))),
    ).toBeLessThan(3);
    action.stop();
    const nod = mixer
      .clipAction(animations.find((c) => c.name === "nod"))
      .play();
    mixer.setTime(0.45);
    expect(Math.abs(pitch() - rest)).toBeLessThan(4);
    nod.stop();
  },
);
