"""Author the cast's scalp contours and individual locks in Blender 4.3."""

import math
import random

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

# Cubic comb paths on each 320-unit source portrait. Each starts at a root
# and follows the photographed part, bend and tip of a specific lock.
COMBS = {
    "hana": [
        (151, 14, 95, 26, 95, 69, 79, 121),
        (151, 16, 117, 29, 111, 79, 92, 143),
        (151, 20, 132, 38, 123, 75, 112, 111),
        (155, 34, 151, 62, 146, 87, 139, 109),
        (160, 35, 161, 64, 163, 87, 166, 119),
        (165, 29, 180, 50, 194, 85, 205, 112),
        (162, 14, 214, 27, 215, 85, 235, 124),
        (101, 54, 53, 117, 75, 204, 43, 265),
        (89, 77, 55, 167, 88, 225, 72, 288),
        (82, 139, 85, 190, 116, 236, 91, 280),
        (219, 53, 250, 111, 227, 210, 271, 258),
        (229, 82, 267, 152, 233, 207, 281, 263),
    ],
    "isol": [
        (160, 13, 133, 21, 98, 53, 94, 99),
        (159, 19, 132, 39, 136, 80, 92, 140),
        (155, 25, 124, 46, 136, 84, 101, 115),
        (160, 17, 177, 28, 182, 61, 207, 97),
        (161, 18, 204, 33, 201, 76, 228, 117),
        (177, 14, 231, 35, 252, 81, 238, 130),
        (113, 45, 80, 78, 87, 123, 81, 145),
        (89, 112, 73, 156, 92, 181, 103, 210),
        (91, 132, 84, 159, 89, 190, 107, 214),
        (231, 100, 248, 147, 230, 177, 221, 208),
    ],
    "seorin": [
        (182, 10, 140, 18, 131, 50, 113, 72),
        (178, 15, 131, 36, 144, 78, 105, 132),
        (174, 18, 135, 48, 144, 94, 98, 144),
        (178, 11, 107, 16, 100, 78, 66, 114),
        (179, 12, 209, 23, 228, 60, 229, 111),
        (193, 17, 240, 35, 238, 90, 244, 127),
        (86, 77, 86, 114, 55, 147, 59, 188),
        (69, 145, 53, 175, 45, 206, 79, 226),
        (87, 141, 60, 176, 66, 210, 103, 229),
        (237, 103, 254, 145, 240, 193, 266, 212),
        (253, 131, 257, 174, 254, 207, 278, 213),
    ],
    "doyun": [
        (146, 5, 105, 16, 107, 54, 75, 86),
        (151, 13, 113, 34, 121, 75, 96, 117),
        (149, 24, 141, 53, 143, 89, 120, 111),
        (150, 22, 139, 52, 156, 87, 137, 106),
        (157, 11, 173, 33, 187, 79, 174, 113),
        (163, 17, 185, 33, 207, 79, 200, 107),
        (170, 8, 211, 14, 226, 62, 232, 110),
        (98, 50, 83, 68, 64, 99, 84, 123),
        (216, 37, 242, 49, 265, 93, 242, 123),
    ],
    "jihu": [
        (159, 8, 139, 7, 111, 24, 109, 49),
        (159, 18, 128, 33, 146, 73, 117, 102),
        (147, 16, 118, 34, 138, 76, 98, 117),
        (139, 17, 103, 34, 108, 65, 74, 77),
        (164, 13, 191, 19, 184, 54, 218, 85),
        (167, 24, 202, 30, 184, 77, 212, 110),
        (187, 20, 226, 24, 207, 65, 251, 82),
        (85, 56, 79, 73, 51, 86, 75, 119),
        (233, 70, 275, 83, 242, 102, 245, 132),
        (227, 87, 235, 102, 257, 102, 243, 122),
    ],
    "hyeonu": [
        (212, 13, 156, 10, 144, 46, 103, 63),
        (209, 13, 154, 2, 140, 37, 90, 53),
        (204, 7, 138, 8, 126, 33, 89, 44),
        (201, 17, 162, 24, 156, 43, 117, 58),
        (209, 20, 225, 29, 207, 62, 211, 89),
        (213, 18, 244, 39, 222, 70, 236, 119),
        (221, 17, 249, 41, 250, 85, 240, 118),
        (109, 43, 85, 54, 74, 83, 81, 111),
        (100, 59, 80, 68, 78, 91, 91, 121),
    ],
}


def _texture(mesh, slot):
    nodes = mesh.materials[slot].node_tree.nodes
    image = next(n.image for n in nodes if n.type == "TEX_IMAGE" and n.image)
    w, h = image.size
    pixels = np.empty(w * h * 4, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    atlas = pixels.reshape(h, w, 4)
    # Blender exposes packed 8-bit image bytes normalized to [0,1].
    # COLOR_0 uses scene-linear RGB; match the sRGB image sampler in glTF.
    rgb = atlas[:, :, :3]
    rgb[:] = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    return atlas


def _sample(atlas, uv):
    h, w = atlas.shape[:2]
    x, y = np.clip(np.asarray(uv), 0.001, 0.999)
    return atlas[int(y * h), int(x * w)]


def _bvh(mesh, vertices, slot):
    polygons = [p for p in mesh.polygons if p.material_index == slot]
    tree = BVHTree.FromPolygons(vertices, [p.vertices[:] for p in polygons])
    return tree, polygons


def _points(mesh):
    raw = np.empty(3 * len(mesh.vertices), dtype=np.float32)
    mesh.vertices.foreach_get("co", raw)
    return raw.reshape(-1, 3)


def _bezier(control, t):
    a, b, c, d = np.reshape(control, (4, 2))
    rest = 1 - t
    return rest**3 * a + 3 * rest**2 * t * b + 3 * rest * t**2 * c + t**3 * d


def _seat_hairline(obj, face, slot, controls, character):
    """Smooth triangulation and seat the roots on the measured forehead via ray casts."""
    mesh = obj.data
    pts = _points(mesh)
    uvs = np.zeros((len(pts), 2))
    affected = np.zeros(len(pts), dtype=bool)
    front = np.zeros(len(pts), dtype=bool)
    for polygon in mesh.polygons:
        if mesh.materials[polygon.material_index].name not in {"Groom fibers", "Hairline"}:
            continue
        polygon.use_smooth = True
        for vi, li in zip(polygon.vertices, polygon.loop_indices, strict=True):
            affected[vi] = True
            if polygon.material_index == slot:
                uvs[vi] = mesh.uv_layers.active.data[li].uv
                front[vi] = True

    # Laplacian relaxation across adjacent follicles removes hard horizontal
    # ridges in the photographic outline, keeping the silhouette and UVs.
    edges = np.array([e.vertices[:] for e in mesh.edges])
    edges = edges[affected[edges].all(axis=1)]
    i, j = np.concatenate((edges, edges[:, ::-1])).T
    counts = np.maximum(1, np.bincount(i, minlength=len(pts)))[:, None]
    for _ in range(8):
        total = np.zeros_like(pts)
        np.add.at(total, i, pts[j])
        pts[affected] += (total[affected] / counts[affected] - pts[affected]) * (0.20, 0.48, 0.17)

    face_matrix = obj.matrix_world.inverted() @ face.matrix_world
    skin = BVHTree.FromPolygons(
        [face_matrix @ v.co for v in face.data.vertices],
        [p.vertices[:] for p in face.data.polygons],
    )
    profile = np.column_stack((uvs[front, 0], 1 - uvs[front, 1])) * 320
    front_ids = np.flatnonzero(front)
    lift = np.zeros(len(profile))
    for path in controls:
        guide = np.array([_bezier(path, t) for t in np.linspace(0, 1, 30)])
        offsets = profile[:, None, :] - guide[None, :, :]
        closest = np.einsum("ijk,ijk->ij", offsets, offsets).argmin(axis=1)
        distances_sq = (offsets[np.arange(len(profile)), closest] ** 2).sum(axis=1)
        lift += 0.0035 * np.exp(-distances_sq / 28) * np.sin(math.pi * closest / 29)
    for vi, xy, body in zip(front_ids, profile, np.minimum(0.006, lift), strict=True):
        x, y, z = pts[vi]
        if 36 < xy[1] < 146 and abs(x) < 0.195:
            point, _, _, _ = skin.ray_cast((x, -0.55, z), (0, 1, 0))
            if point and point.y < -0.035:
                # Leave the body of the curl raised; roots settle smoothly.
                falloff = np.clip((xy[1] - 38) / 29, 0, 1) * np.clip((151 - xy[1]) / 23, 0, 1)
                delta = np.clip(point.y - 0.0012 - y, -0.008, 0.043)
                pts[vi, 1] += delta * falloff
                if character == "hana":
                    # Taper embedded bangs into the same surface as the
                    # photographed forehead, without an opaque strip above it.
                    side = abs(xy[0] - 161)
                    edge = np.clip((xy[1] - 40 - 0.46 * side) / 12, 0, 1) * np.clip(
                        (72 - side) / 14, 0, 1
                    )
                    pts[vi, 1] += edge * (point.y - 0.0007 - pts[vi, 1])
                    body *= 1 - edge
        pts[vi, 1] -= body
    mesh.vertices.foreach_set("co", pts.astype(np.float32).ravel())
    mesh.update()
    if mesh.has_custom_normals:
        bpy.context.view_layer.objects.active = obj
        bpy.ops.mesh.customdata_custom_splitnormals_clear()
    # Relate undistorted UVs to head-local X/Z for projected comb paths.
    interior = front & (uvs[:, 0] > 0.29) & (uvs[:, 0] < 0.71)
    basis = np.column_stack((uvs[interior, 0], 1 - uvs[interior, 1], np.ones(interior.sum())))
    return np.linalg.lstsq(basis, pts[interior][:, [0, 2]], rcond=None)[0], pts


def _ribbon(points, normals, colors, radius, vertices, faces, vertex_colors):
    if len(points) < 7:
        return
    for j, (point, normal, color) in enumerate(zip(points, normals, colors, strict=True)):
        t = j / (len(points) - 1)
        tangent = (points[min(len(points) - 1, j + 1)] - points[max(0, j - 1)]).normalized()
        lateral = tangent.cross(normal).normalized()
        width = radius * (0.02 + math.sin(math.pi * t) ** 0.68)
        point = point + normal * width * 0.32
        for col, (offset, bulge) in enumerate(((-1, 0), (-0.28, 0.65), (0.38, 0.60), (1, 0))):
            vertices.append(point + width * (lateral * offset + normal * bulge))
            vertex_colors.append((*np.clip(color * (0.91 + 0.055 * math.sin(col)), 0, 1), 1))
            if j and col:
                end = len(vertices) - 1
                faces.append((end - 5, end - 4, end, end - 1))


def refine_hair(character: str):
    """Sculpt the scalp and add fitted tapered clumps to an imported cast scene."""
    controls = COMBS[character]
    obj = bpy.data.objects["Head"]
    mesh = obj.data
    slot = mesh.materials.find("Hairline")
    rear_slot = mesh.materials.find("Groom fibers")
    fit, pts = _seat_hairline(obj, bpy.data.objects["FaceSurface"], slot, controls, character)
    scalp, _ = _bvh(mesh, pts, slot)
    back, rear_polys = _bvh(mesh, pts, rear_slot)
    atlas = _texture(mesh, slot)
    rear_atlas = _texture(mesh, rear_slot)
    rng = random.Random(character)
    vertices, faces, colors = [], [], []
    # The clumps lift into shallow ridges that cast shadows. Smaller sister
    # strands share the root and separate towards the tips.
    for control in controls:
        path = np.array(control).reshape(4, 2)
        for k in range(6):
            base_offset = rng.uniform(-7, 7)
            wiggle = rng.uniform(-2.0, 2.0)
            radius = rng.uniform(0.00035, 0.00105) if k else rng.uniform(0.0014, 0.0023)
            phase = rng.uniform(0, math.tau)
            strand, normals, tint = [], [], []
            previous_normal = Vector((0, -1, 0))
            for t in np.linspace(0.018, 0.98, 26):
                xy = _bezier(path, t)
                deriv = _bezier(path, min(0.999, t + 0.02)) - _bezier(path, max(0, t - 0.02))
                sideways = np.array([-deriv[1], deriv[0]]) / max(0.001, np.linalg.norm(deriv))
                xy += sideways * (
                    base_offset * (0.55 + 0.45 * t) + wiggle * math.sin(4 * t + phase)
                )
                uv = (xy[0] / 320, 1 - xy[1] / 320)
                sample = _sample(atlas, uv)
                x, z = np.array((xy[0] / 320, xy[1] / 320, 1)) @ fit
                pt, norm, _, _ = scalp.ray_cast((x, -0.55, z), (0, 1, 0))
                if pt is None or sample[3] < 0.34:
                    if len(strand) > 6:
                        break
                    strand, normals, tint = [], [], []
                    continue
                if norm.y > 0:
                    norm.negate()
                norm = (norm * 0.35 + previous_normal * 0.65).normalized()
                previous_normal = norm
                # Keep geometry seated at the roots and tips, even at the part.
                pt += norm * (0.00035 + 0.0013 * math.sin(math.pi * t) ** 1.3)
                strand.append(pt)
                normals.append(norm)
                # Exclude skin-colored pixels at the edge of a fine forehead strand.
                tint.append(np.minimum(sample[:3], (0.091, 0.071, 0.061)) * (0.83 + 0.08 * k))
            _ribbon(strand, normals, tint, radius, vertices, faces, colors)

    # Model a separate layer on the occiput using radial rays into the rear
    # scalp. These fibers have genuine depth when the head orbits.
    tips = {"hana": 271, "isol": 169, "seorin": 206, "doyun": 141, "jihu": 150, "hyeonu": 135}
    for k in range(56):
        theta = math.pi * (0.53 + 0.94 * k / 55)
        curl = rng.uniform(0.04, 0.13)
        end = tips[character] + rng.uniform(-13, 9)
        strand, normals, tint = [], [], []
        for t in np.linspace(0, 1, 21):
            py = 18 + (end - 18) * t
            z = (np.array((0.5, py / 320, 1)) @ fit)[1]
            angle = theta + curl * math.sin(5 * t + theta) * math.sin(math.pi * t)
            radial = Vector((math.sin(angle), -math.cos(angle), 0))
            start = radial * 0.55 + Vector((0, 0.015, z))
            point, norm, idx, _ = back.ray_cast(start, -radial)
            if point is None:
                continue
            if norm.dot(radial) < 0:
                norm.negate()
            # Sampling at the polygon center avoids growing a wisp from a
            # transparent nape or from the seam between the two UV islands.
            uvs = [mesh.uv_layers.active.data[li].uv for li in rear_polys[idx].loop_indices]
            sample = _sample(rear_atlas, np.mean(uvs, axis=0))
            if sample[3] < 0.50:
                if len(strand) > 6:
                    break
                strand, normals, tint = [], [], []
                continue
            strand.append(point + norm * 0.0018 * math.sin(math.pi * t))
            normals.append(norm)
            tint.append(sample[:3] * 1.04)
        _ribbon(strand, normals, tint, rng.uniform(0.0007, 0.00165), vertices, faces, colors)

    for index in (slot, rear_slot):
        shader = next(
            n for n in mesh.materials[index].node_tree.nodes if n.type == "BSDF_PRINCIPLED"
        )
        shader.inputs["Roughness"].default_value = 0.58
        shader.inputs["Specular IOR Level"].default_value = 0.27
    strands = bpy.data.meshes.new("Combed locks")
    strands.from_pydata(vertices, [], faces)
    strands.update()
    for poly in strands.polygons:
        poly.use_smooth = True
    attr = strands.color_attributes.new(name="Fiber color", type="FLOAT_COLOR", domain="POINT")
    attr.data.foreach_set("color", np.array(colors, dtype=np.float32).ravel())
    swept = bpy.data.objects.new("Combed locks", strands)
    bpy.context.collection.objects.link(swept)
    swept.parent = obj
    mat = bpy.data.materials.new("Cuticle")
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Roughness"].default_value = 0.62
    shader.inputs["Specular IOR Level"].default_value = 0.14
    color = mat.node_tree.nodes.new("ShaderNodeVertexColor")
    color.layer_name = attr.name
    mat.node_tree.links.new(color.outputs["Color"], shader.inputs["Base Color"])
    strands.materials.append(mat)
