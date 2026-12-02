import { BufferAttribute, Mesh, type Group } from "three";
import { MeshoptSimplifier } from "meshoptimizer/meshopt_simplifier.module.js";

/** Reduce only the index buffer. Weights, expressions, UVs and textures keep their original vertices. */
export async function fitCastDetail(model: Group, current: () => boolean) {
  if (!MeshoptSimplifier.supported) return;
  await MeshoptSimplifier.ready;
  if (!current()) return;
  const fullBody = Number(model.userData.companionHeight) > 0;
  const processed = new Set<Mesh["geometry"]>();
  model.traverse((object) => {
    if (!(object instanceof Mesh) || processed.has(object.geometry)) return;
    const geometry = object.geometry;
    processed.add(geometry);
    const index = geometry.index;
    const position = geometry.getAttribute("position");
    if (!index || !position || geometry.groups.length || index.count < 360)
      return;
    const faceSkin = /ICTFace|ICT Light|multiview complexion/i.test(
      object.name +
        " " +
        geometry.name +
        " " +
        [object.material]
          .flat()
          .map((m) => m.name)
          .join(" "),
    );
    const minTriangles = fullBody
      ? faceSkin
        ? 1600
        : 36
      : geometry.morphAttributes.position?.length
        ? 2400
        : 96;
    const target =
      3 *
      Math.max(
        minTriangles,
        Math.floor((index.count * (fullBody ? 0.055 : 0.14)) / 3),
      );
    if (target >= index.count) return;

    const points = new Float32Array(position.count * 3);
    for (let i = 0; i < position.count; i++) {
      points[3 * i] = position.getX(i);
      points[3 * i + 1] = position.getY(i);
      points[3 * i + 2] = position.getZ(i);
    }
    const [triangles] = MeshoptSimplifier.simplify(
      new Uint32Array(index.array),
      points,
      3,
      target,
      0.035,
    );
    if (triangles.length >= index.count) return;
    geometry.dispose();
    const indices =
      position.count > 65535 ? triangles : new Uint16Array(triangles);
    geometry.setIndex(new BufferAttribute(indices, 1));
  });
}
