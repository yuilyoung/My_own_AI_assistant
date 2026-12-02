// @vitest-environment jsdom
import { Vector3 } from "three";
import { expect, it } from "vitest";
import { createPortraitCamera } from "./CastModel3DCamera";

it("keeps an extended fingertip inside the full-body view on narrow screens", () => {
  const portrait = createPortraitCamera(document.createElement("canvas"));
  portrait.fitBody(1.85);
  const fingertip = new Vector3(-0.7, 1.29, 0.21);
  const project = (aspect: number) => {
    portrait.resize(aspect);
    portrait.camera.updateMatrixWorld();
    return fingertip.clone().project(portrait.camera);
  };
  const standard = project(4 / 5);
  expect(Math.abs(standard.x)).toBeLessThan(1);
  const narrow = project(0.65);
  expect(narrow.x).toBeCloseTo(standard.x, 6);
  expect(Math.abs(narrow.y)).toBeLessThan(1);
  portrait.dispose();
});
