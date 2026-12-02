"""Build a dimensional, expression-ready head fitted to its original portrait.

The stored face fit contains positions measured on each project-owned portrait.
Eye inserts move within cut eyelid openings. The lip opening, lids, brows and
cheeks share the surrounding face topology for continuous skin deformation.
"""

import json
import math
from collections import Counter

import numpy as np

EYES = {
    "R": (
        [33, 246, 161, 160, 159, 158, 157, 173, 133],
        [33, 7, 163, 144, 145, 153, 154, 155, 133],
        468,
    ),
    "L": (
        [362, 398, 384, 385, 386, 387, 388, 466, 263],
        [362, 382, 381, 380, 374, 373, 390, 249, 263],
        473,
    ),
}
LIP_TOP = [78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308]
LIP_BOTTOM = [78, 95, 88, 178, 87, 14, 317, 402, 318, 324, 308]


def outline(triangles):
    """Walk the outer boundary of the measured facial triangulation."""
    counts = Counter(
        tuple(sorted((a, b))) for a, b, c in triangles for a, b in ((a, b), (b, c), (c, a))
    )
    neighbors = {}
    for (a, b), frequency in counts.items():
        if frequency == 1:
            neighbors.setdefault(a, []).append(b)
            neighbors.setdefault(b, []).append(a)
    order = [min(neighbors)]
    while True:
        options = neighbors[order[-1]]
        nxt = options[0] if len(order) == 1 or options[0] != order[-2] else options[1]
        if nxt == order[0]:
            return order
        order.append(nxt)


def add_fitted_face(m, c, assets, base):
    from cast_materials import skin_atlas
    from PIL import Image

    raw = json.loads((assets / "portrait-fit.json").read_text())[c.name]
    uvs = np.asarray(raw["points"])
    triangles = np.asarray(raw["triangles"])
    path = assets / "portraits" / (c.name + ".jpg")
    portrait = Image.open(path).convert("RGB")
    m.portrait_image = portrait
    m.texture("portrait", skin_atlas(portrait, uvs))
    scale = 0.855 if c.masculine else 0.838
    u0 = (uvs[234, 0] + uvs[454, 0]) * 0.5
    v0 = uvs[152, 1]
    m.portrait_uv = lambda x, y: (u0 + x / scale, v0 - (y - base) / scale)
    pts = np.column_stack(
        (
            (uvs[:, 0] - u0) * scale,
            base + (v0 - uvs[:, 1]) * scale,
            0.153 - uvs[:, 2] * scale * 0.94,
        )
    )

    def uv(points):
        return np.array([m.portrait_uv(x, y) for x, y, _ in points])

    verts = pts[:468]
    m.pivot("FaceSurface", m.origin["Head"], "Head")
    remove = [set(up + lo) for up, lo, _ in EYES.values()] + [set(LIP_TOP + LIP_BOTTOM)]
    keep = [list(reversed(t)) for t in triangles if not any(set(t) <= region for region in remove)]
    # Curl the actual face perimeter around the mandible, temples and nape.
    # Shared vertices across the cheek and chin avoid a second silhouette or
    # a normal seam when the head turns away from the camera.
    perimeter = np.asarray(outline(triangles))
    boundary = verts[perimeter]
    if (
        np.sum(
            boundary[:, 0] * np.roll(boundary[:, 1], -1)
            - boundary[:, 1] * np.roll(boundary[:, 0], -1)
        )
        > 0
    ):
        perimeter = perimeter[::-1]
        boundary = verts[perimeter]
    top_weight = np.clip((boundary[:, 1] - base - 0.28) / 0.13, 0, 1)
    side_weight = np.clip((boundary[:, 1] - base) / 0.13, 0, 1)
    outer = boundary.copy()
    outer[:, 0] += np.sign(outer[:, 0]) * 0.004 * side_weight
    outer[:, 1] += 0.122 * top_weight**1.4 - 0.005 * (1 - side_weight)
    outer[:, 2] -= 0.026 + 0.071 * top_weight
    back = outer.copy()
    back[:, 0] *= 0.92
    back[:, 1] = base + 0.27 + (back[:, 1] - base - 0.27) * 0.77
    back[:, 2] = -0.122
    nape = back.copy()
    nape[:, 0] *= 0.65
    nape[:, 1] = base + 0.27 + (nape[:, 1] - base - 0.27) * 0.69
    nape[:, 2] = -0.196
    cap = nape.copy()
    cap[:, 0] *= 0.008
    cap[:, 1] = base + 0.26 + (cap[:, 1] - base - 0.26) * 0.008
    cap[:, 2] = -0.205
    front_uv = uvs[:468, :2].copy()
    boundary_uv = front_uv[perimeter].copy()
    # Continue the photographed skin along the jaw sides. Mapping straight
    # past the photo silhouette would bring its gray background onto the chin.
    skin_uv = boundary_uv.copy()
    skin_uv[:, 0] += (u0 - skin_uv[:, 0]) * 0.19
    skin_uv[:, 1] -= 0.031 * (1 - top_weight)
    surface_parts = [verts]
    uv_parts = [front_uv]
    prev = perimeter
    vertex_count = len(verts)
    for fraction in np.linspace(0, 1, 7)[1:]:
        row = boundary * (1 - fraction) + outer * fraction
        row[:, 2] += 0.015 * top_weight * math.sin(fraction * math.pi)
        coord = boundary_uv * (1 - fraction) + skin_uv * fraction
        coord = coord * (1 - top_weight[:, None]) + uv(row) * top_weight[:, None]
        surface_parts.append(row)
        uv_parts.append(coord)
    surface_parts.extend((back, nape, cap))
    uv_parts.extend((skin_uv, skin_uv, skin_uv))
    for row in surface_parts[1:]:
        indices = np.arange(len(row)) + vertex_count
        for j in range(len(indices)):
            k = (j + 1) % len(indices)
            keep.extend(((prev[j], prev[k], indices[k]), (prev[j], indices[k], indices[j])))
        prev = indices
        vertex_count += len(row)
    keep.extend((prev[0], prev[j], prev[j + 1]) for j in range(1, len(prev) - 1))
    m.add("FaceSurface", "portrait", np.concatenate(surface_parts), keep, np.concatenate(uv_parts))
    expressions = {}
    x, y, z = verts.T

    def gaussian(cx, cy, w, h):
        return np.exp(-(((x - cx) / w) ** 2) - ((y - cy) / h) ** 2)

    for side, (upper, lower, iris_id) in EYES.items():
        eye = pts[iris_id]
        m.pivot("Lid" + side, eye, "Head")
        m.pivot("Eye" + side, eye, "Lid" + side)
        m.pivot("Brow" + side, eye + np.array((0, 0.039, 0)), "Head")
        upper_pts, lower_pts = pts[upper], pts[lower]
        across = np.linspace(upper_pts[0, 0], upper_pts[-1, 0], 25)
        top = np.column_stack(
            (
                across,
                np.interp(across, upper_pts[:, 0], upper_pts[:, 1]),
                np.interp(across, upper_pts[:, 0], upper_pts[:, 2]),
            )
        )
        bottom = np.column_stack(
            (
                across,
                np.interp(across, lower_pts[:, 0], lower_pts[:, 1]),
                np.interp(across, lower_pts[:, 0], lower_pts[:, 2]),
            )
        )
        surface = []
        coords = []
        for v in np.linspace(0, 1, 7):
            row = bottom * (1 - v) + top * v
            row[:, 2] += 0.0018 + 0.006 * np.sin(np.linspace(0, math.pi, 25)) * math.sin(
                v * math.pi
            )
            surface.append(row)
            # Sample the sclera near each canthus, preserving local skin tone
            # and the changing darkness toward the upper lid.
            samples = uv(row)
            for j, t in enumerate(np.linspace(0, 1, 25)):
                if t < 0.5:
                    samples[j] = uv(row)[int(3 + 2 * math.sin(math.pi * t))]
                else:
                    samples[j] = uv(row)[int(19 + 2 * math.sin(math.pi * t))]
            coords.append(samples)
        m.grid("Lid" + side, "portrait", surface, uv=coords)

        width = (pts[iris_id + 1, 0] - pts[iris_id + 3, 0]) / 2
        circle = [eye.copy()]
        for t in np.linspace(0, 2 * math.pi, 49)[:-1]:
            vertex = eye + np.array([math.cos(t) * width, math.sin(t) * width, 0.0])
            vertex[1] = np.clip(
                vertex[1],
                np.interp(vertex[0], across, bottom[:, 1]),
                np.interp(vertex[0], across, top[:, 1]),
            )
            circle.append(vertex)
        circle = np.array(circle)
        # Place the iris on the convex globe between both lids.
        for vertex in circle:
            top_y = np.interp(vertex[0], across, top[:, 1])
            low_y = np.interp(vertex[0], across, bottom[:, 1])
            v = np.clip((vertex[1] - low_y) / max(top_y - low_y, 0.00001), 0, 1)
            wx = (vertex[0] - across[0]) / (across[-1] - across[0])
            vertex[2] = np.interp(vertex[0], across, top[:, 2]) * v + np.interp(
                vertex[0], across, bottom[:, 2]
            ) * (1 - v)
            vertex[2] += 0.004 + 0.007 * math.sin(wx * math.pi) * math.sin(v * math.pi)
        m.add(
            "Eye" + side, "portrait", circle, [(0, j, 1 + j % 48) for j in range(1, 49)], uv(circle)
        )

        blink = np.zeros_like(verts)
        top_at = np.interp(x, across, top[:, 1])
        bottom_at = np.interp(x, across, bottom[:, 1])
        eyelid_height = np.maximum(0, top_at - bottom_at)
        blink[:, 1] = np.where(
            y >= (top_at + bottom_at) / 2,
            -0.65 * eyelid_height * np.exp(-(((y - top_at) / 0.015) ** 2)),
            0.35 * eyelid_height * np.exp(-(((y - bottom_at) / 0.013) ** 2)),
        )
        blink[:, 1] *= (x >= across[0]) & (x <= across[-1])
        expressions["blink" + side] = blink
        brow = np.zeros_like(verts)
        brow[:, 1] = 0.010 * gaussian(eye[0], eye[1] + 0.043, 0.044, 0.019)
        expressions["browRaise" + side] = brow

    mid = (pts[13] + pts[14]) / 2
    m.pivot("Mouth", mid, "Head")
    m.pivot("JawLip", mid, "Mouth")
    m.pivot("MouthOpen", mid, "Mouth")
    m.nodes[m.index["MouthOpen"]]["scale"] = [1, 0.02, 1]
    lips = pts[LIP_TOP].copy()
    # A mouth cavity, upper teeth and tongue are exposed by jaw articulation.
    t = np.linspace(-1, 1, len(lips))
    depth = 1 - t * t
    lips[:, 2] -= 0.002
    floor = lips.copy()
    floor[:, 1] -= 0.029 * depth
    floor[:, 2] -= 0.001
    ceiling = lips.copy()
    ceiling[:, 1] += 0.001 * depth
    teeth = lips.copy()
    teeth[:, 1] -= 0.0050 * depth
    tongue = floor.copy()
    tongue[:, 1] += 0.007 * depth
    m.grid("MouthOpen", "623a3e", [floor, ceiling])
    m.grid(
        "MouthOpen",
        "d6c8b6",
        [teeth + np.array([0, 0, 0.0007]), ceiling + np.array([0, 0, 0.0007])],
    )
    m.grid(
        "MouthOpen", "a66e70", [floor + np.array([0, 0, 0.0008]), tongue + np.array([0, 0, 0.0008])]
    )

    opening = np.zeros_like(verts)
    corner = max(mid[0] - pts[78, 0], pts[308, 0] - mid[0])
    seam = np.interp(x, pts[LIP_BOTTOM, 0], pts[LIP_BOTTOM, 1])
    below = y < seam
    below[LIP_BOTTOM] = True
    below[LIP_TOP] = False
    lip_weight = np.clip(1 - ((x - mid[0]) / corner) ** 2, 0, 1)
    opening[below, 1] = (
        -0.029 * lip_weight[below] * np.exp(-(((y[below] - seam[below]) / 0.068) ** 2))
    )
    opening[:, 1] -= 0.004 * gaussian(mid[0], base + 0.014, 0.074, 0.030)
    opening[:, 2] = opening[:, 1] * 0.12
    expressions["jawOpen"] = opening
    smile = np.zeros_like(verts)
    for endpoint in (pts[78], pts[308]):
        weight = gaussian(endpoint[0], endpoint[1], 0.031, 0.030)
        smile[:, 1] += 0.008 * weight
        smile[:, 0] += 0.004 * np.sign(endpoint[0] - mid[0]) * weight
    expressions["smile"] = smile
    rounding = np.zeros_like(verts)
    rounding[:, 0] = -(x - mid[0]) * 0.23 * gaussian(mid[0], mid[1], 0.075, 0.024)
    rounding[:, 2] = 0.006 * gaussian(mid[0], mid[1], 0.063, 0.025)
    expressions["round"] = rounding
    # Continue lower-face deformations over the first mandible rings, fading
    # before the nape. Every target addresses the same closed head topology.
    for key, delta in expressions.items():
        bands = [delta] + [delta[perimeter] * w for w in (0.85, 0.65, 0.44, 0.25, 0.10, 0, 0, 0, 0)]
        expressions[key] = np.concatenate(bands)
    m.morphs["FaceSurface"] = expressions

    for endpoint, sign in [(234, -1), (454, 1)]:
        anchor = verts[endpoint]
        ear_rows = []
        # Shallow concha, raised helix and a rounded earlobe.
        for radius in np.linspace(0.01, 1, 11):
            ring = []
            for angle in np.arange(40) * math.tau / 40:
                dx = math.cos(angle) * 0.025 * radius
                dy = math.sin(angle) * 0.055 * radius
                ring.append(
                    (
                        anchor[0] + sign * 0.016 + dx,
                        anchor[1] - 0.004 + dy,
                        anchor[2]
                        + 0.012
                        + 0.014 * math.exp(-(((radius - 0.76) / 0.17) ** 2))
                        - 0.008 * radius
                        - 0.2 * abs(dx),
                    )
                )
            ear_rows.append(ring)
        m.grid("Head", "portrait", ear_rows, True, uv=[uv(r) for r in ear_rows])
