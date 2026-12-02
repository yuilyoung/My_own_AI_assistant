import { Group, Mesh, SphereGeometry } from "three";
import { expect, it } from "vitest";
import { fitCastDetail } from "./CastModel3DDetail";

it("reduces triangles while keeping the face expressions and UVs attached to the original vertices", async () => {
  const model = new Group();
  const geometry = new SphereGeometry(1, 96, 72);
  const positions = geometry.getAttribute("position");
  const uv = geometry.getAttribute("uv");
  const expression = positions.clone();
  geometry.morphAttributes.position = [expression];
  const original = geometry.getIndex()!;
  model.add(new Mesh(geometry));
  await fitCastDetail(model, () => false);
  expect(geometry.getIndex()).toBe(original);
  await fitCastDetail(model, () => true);
  const reduced = geometry.getIndex()!;
  expect(reduced.count).toBeLessThan(original.count);
  expect(reduced.count).toBeGreaterThanOrEqual(3 * 2300);
  expect(Math.max(...reduced.array)).toBeLessThan(positions.count);
  expect(geometry.getAttribute("position")).toBe(positions);
  expect(geometry.getAttribute("uv")).toBe(uv);
  expect(geometry.morphAttributes.position[0]).toBe(expression);
});
