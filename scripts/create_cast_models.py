"""Build the six original, articulated companion portraits as self-contained glTF.

Run with Python, NumPy, Pillow and Blender 4.3+. Coordinates are in glTF space (Y up, Z toward the
camera). Each visible part is expressed in rest coordinates and attached to a
local pivot. Facial markings and garment seams sit on the underlying surfaces.
"""

import argparse
import json
import math
import struct
import subprocess
import tempfile
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from cast_faces import add_fitted_face
from cast_hair import add_hair
from cast_materials import roughness

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "apps/web/src/models3d"
TAU = 2 * math.pi


@dataclass(frozen=True)
class Character:
    name: str
    coat: str
    shirt: str
    masculine: bool


CAST = [
    Character("hana", "283048", "fff6f0", False),
    Character("isol", "a4bed8", "fff8e8", False),
    Character("seorin", "f5eee4", "e1d2c2", False),
    Character("doyun", "27344a", "edf1ee", True),
    Character("jihu", "c9bda4", "f1e8d9", True),
    Character("hyeonu", "484e51", "484757", True),
]


class Model:
    def __init__(self):
        self.nodes = []
        self.origin = {}
        self.index = {}
        self.parts = defaultdict(dict)
        self.textures = {}
        self.morphs = {}

    def pivot(self, name, location, parent=None):
        self.origin[name] = np.array(location, dtype=float)
        self.index[name] = len(self.nodes)
        translation = self.origin[name] - (self.origin[parent] if parent else 0)
        self.nodes.append({"name": name, "translation": translation.tolist()})
        if parent:
            self.nodes[self.index[parent]].setdefault("children", []).append(self.index[name])

    def texture(self, name, image_bytes, mime="image/jpeg", alpha=False):
        self.textures[name] = (image_bytes, mime, alpha)
        return name

    def add(self, node, material, vertices, triangles, uv=None):
        verts, faces, texcoords = self.parts[node].setdefault(material, ([], [], []))
        if uv is not None:
            if len(uv) != len(vertices):
                raise ValueError("Each surface vertex requires a UV coordinate")
            texcoords.extend(np.asarray(uv).tolist())
        offset = len(verts)
        verts.extend((np.asarray(vertices) - self.origin[node]).tolist())
        faces.extend((np.asarray(triangles) + offset).tolist())

    def grid(self, node, material, rows, closed=False, uv=None):
        n = len(rows[0])
        faces = []
        for r in range(len(rows) - 1):
            for j in range(n if closed else n - 1):
                a, b = r * n + j, r * n + (j + 1) % n
                faces.extend(((a, b, b + n), (a, b + n, a + n)))
        self.add(
            node,
            material,
            np.reshape(rows, (-1, 3)),
            faces,
            None if uv is None else np.reshape(uv, (-1, 2)),
        )

    def oval(self, node, mat, center, size, sides=20, levels=12):
        x, y, z = center
        rx, ry, rz = size
        rows = []
        for lat in np.linspace(-math.pi / 2, math.pi / 2, levels + 1):
            rows.append(
                [
                    (
                        x + rx * math.cos(lat) * math.sin(t),
                        y + ry * math.sin(lat),
                        z + rz * math.cos(lat) * math.cos(t),
                    )
                    for t in np.arange(sides) * TAU / sides
                ]
            )
        self.grid(node, mat, rows, True)

    def loft(self, node, mat, sections, sides=32):
        """Horizontal, elliptic cross sections from bottom to top."""
        rows = [
            [
                (x + rx * math.sin(t), y, z + rz * math.cos(t))
                for t in np.arange(sides) * TAU / sides
            ]
            for x, y, z, rx, rz in sections
        ]
        self.grid(node, mat, rows, True)

    def tube(self, node, material, points, widths, depth=1, sides=8):
        points = np.array(points, dtype=float)
        rows = []
        for j, (point, width) in enumerate(zip(points, widths, strict=True)):
            tangent = points[min(j + 1, len(points) - 1)] - points[max(0, j - 1)]
            tangent /= np.linalg.norm(tangent)
            axis = np.cross(tangent, [0.0, 0.0, 1.0])
            norm = np.linalg.norm(axis)
            if norm < 0.001:
                axis = np.cross(tangent, [0.0, 1.0, 0.0])
                norm = np.linalg.norm(axis)
            axis /= norm
            normal = np.cross(tangent, axis)
            rows.append(
                [
                    point + width * (math.cos(t) * axis + depth * math.sin(t) * normal)
                    for t in np.arange(sides) * TAU / sides
                ]
            )
        self.grid(node, material, rows, True)

    def save(self, path):
        binary = bytearray()
        views, accessors, meshes, materials = [], [], [], []
        mat_ids = {}
        textures, images = [], []

        def accessor(data, dtype, gltype, dimensions, target):
            while len(binary) % 4:
                binary.append(0)
            offset = len(binary)
            arr = np.asarray(data, dtype=dtype)
            binary.extend(arr.tobytes())
            view = len(views)
            views.append(
                {"buffer": 0, "byteOffset": offset, "byteLength": arr.nbytes, "target": target}
            )
            item = {
                "bufferView": view,
                "componentType": gltype,
                "count": len(arr),
                "type": dimensions,
            }
            if dimensions == "VEC3":
                item.update(min=arr.min(axis=0).tolist(), max=arr.max(axis=0).tolist())
            accessors.append(item)
            return len(accessors) - 1

        for name, parts in self.parts.items():
            primitives = []
            for mat_name, (vs, fs, uvs) in parts.items():
                if mat_name not in mat_ids:
                    material = {"name": mat_name, "doubleSided": True}
                    pbr = {"metallicFactor": 0, "roughnessFactor": roughness(mat_name)}
                    if mat_name in self.textures:
                        image, mime, alpha = self.textures[mat_name]
                        binary.extend(bytes(-len(binary) % 4))
                        offset = len(binary)
                        binary.extend(image)
                        views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(image)})
                        images.append(
                            {"name": mat_name, "bufferView": len(views) - 1, "mimeType": mime}
                        )
                        textures.append({"source": len(images) - 1})
                        pbr["baseColorTexture"] = {"index": len(textures) - 1}
                        if alpha:
                            material.update(alphaMode="MASK", alphaCutoff=0.3)
                    else:
                        rgb = [int(mat_name[i : i + 2], 16) / 255 for i in (0, 2, 4)]
                        pbr["baseColorFactor"] = [
                            c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb
                        ] + [1]
                    material["pbrMetallicRoughness"] = pbr
                    mat_ids[mat_name] = len(materials)
                    materials.append(material)
                points, tri = np.asarray(vs), np.asarray(fs)
                face_normals = np.cross(
                    points[tri[:, 1]] - points[tri[:, 0]], points[tri[:, 2]] - points[tri[:, 0]]
                )
                norms = np.zeros_like(points)
                for col in range(3):
                    np.add.at(norms, tri[:, col], face_normals)
                lengths = np.linalg.norm(norms, axis=1)
                norms /= np.maximum(lengths, 1e-12)[:, None]
                norms[lengths < 1e-12] = (0, 1, 0)
                indices = tri.ravel()
                primitives.append(
                    {
                        "attributes": {
                            "POSITION": accessor(points, "<f4", 5126, "VEC3", 34962),
                            "NORMAL": accessor(norms, "<f4", 5126, "VEC3", 34962),
                        },
                        "indices": accessor(indices, "<u2", 5123, "SCALAR", 34963),
                        "material": mat_ids[mat_name],
                    }
                )
                primitive = primitives[-1]
                if uvs:
                    if len(uvs) != len(vs):
                        raise ValueError(f"Incomplete UV surface: {name}/{mat_name}")
                    primitive["attributes"]["TEXCOORD_0"] = accessor(
                        uvs, "<f4", 5126, "VEC2", 34962
                    )
                if name in self.morphs:
                    primitive["targets"] = [
                        {"POSITION": accessor(delta, "<f4", 5126, "VEC3", 34962)}
                        for delta in self.morphs[name].values()
                    ]
            self.nodes[self.index[name]]["mesh"] = len(meshes)
            mesh = {"name": name, "primitives": primitives}
            if name in self.morphs:
                mesh.update(
                    weights=[0] * len(self.morphs[name]),
                    extras={"targetNames": list(self.morphs[name])},
                )
            meshes.append(mesh)
        while len(binary) % 4:
            binary.append(0)
        doc = {
            "asset": {"version": "2.0", "generator": "Original companion portrait generator"},
            "scene": 0,
            "scenes": [{"nodes": [0]}],
            "nodes": self.nodes,
            "meshes": meshes,
            "materials": materials,
            "buffers": [{"byteLength": len(binary)}],
            "accessors": accessors,
            "textures": textures,
            "images": images,
            "bufferViews": views,
        }
        meta = json.dumps(doc, separators=(",", ":")).encode()
        meta += b" " * (-len(meta) % 4)
        path.write_bytes(
            struct.pack("<4sII", b"glTF", 2, 28 + len(meta) + len(binary))
            + struct.pack("<I4s", len(meta), b"JSON")
            + meta
            + struct.pack("<I4s", len(binary), b"BIN\0")
            + binary
        )


HEAD_BASE = 1.325


def outfit(m, c):
    from cast_textiles import hand_skin_swatch, textile_swatch

    weaves = {}

    def fabric(label, color, weave):
        name = f"{c.name}-{label}"
        garment = label in {"outerwear", "lapel", "placket", "shirt-pocket", "neck-ribbing"} or (
            label == "turned-collar" and c.name in {"isol", "seorin", "hyeonu"}
        )
        m.texture(name, textile_swatch(color, weave, c.name if garment else None))
        weaves[name] = weave
        return name

    school = c.name in {"hana", "doyun"}
    outer_weave = (
        "twill" if school or c.name == "hyeonu" else "knit" if c.name == "jihu" else "cotton"
    )
    outer = fabric("outerwear", c.coat, outer_weave)
    shirt = fabric("shirt", c.shirt, "cotton")
    broad = {
        "hana": 1.02,
        "doyun": 1.12,
        "isol": 1.10,
        "jihu": 1.23,
        "seorin": 1.12,
        "hyeonu": 1.31,
    }[c.name]
    # From the upper hips to the shoulder line and the inside collar seam.
    # Garment ease changes both the transverse and sagittal silhouette.
    sections = [
        (0.16, 0.278, 0.150),
        (0.24, 0.271, 0.151),
        (0.33, 0.255, 0.151),
        (0.42, 0.256, 0.154),
        (0.56, 0.252, 0.157),
        (0.68, 0.260, 0.169),
        (0.80, 0.280, 0.183),
        (0.90, 0.296, 0.194),
        (0.99, 0.303, 0.190),
        (1.07, 0.309, 0.175),
        (1.125, 0.346, 0.157),
        (1.145, 0.353, 0.149),
        (1.163, 0.346, 0.142),
        (1.180, 0.320, 0.134),
        (1.196, 0.282, 0.126),
        (1.213, 0.231, 0.117),
        (1.232, 0.181, 0.107),
        (1.250, 0.139, 0.096),
        (1.259, 0.106, 0.084),
        (1.264, 0.076, 0.067),
    ]
    ys, ws, ds = zip(*sections, strict=True)
    width_ease = {
        "hana": 0.99,
        "doyun": 0.99,
        "seorin": 0.97,
        "isol": 1.03,
        "jihu": 1.06,
        "hyeonu": 1.03,
    }[c.name]
    slack = {
        "hana": 0.40,
        "doyun": 0.39,
        "seorin": 0.90,
        "isol": 1.0,
        "jihu": 0.66,
        "hyeonu": 0.62,
    }[c.name]

    def dimensions(y):
        waist = 0.075 * (1 - abs(y - 0.55) / 0.55) if c.masculine else 0
        return (np.interp(y, ys, ws) * broad * (width_ease + max(0, waist)), np.interp(y, ys, ds))

    def fold(x, y):
        # The suspended cloth pulls diagonally towards each underarm; below
        # the ribs its folds hang closer to vertical.
        ax = abs(x)
        lower = math.exp(-(((y - 0.55) / 0.42) ** 2))
        side = math.exp(-(((ax - 0.20) / 0.082) ** 2) - ((y - 0.90) / 0.21) ** 2)
        return slack * (
            0.0055 * lower * math.sin(68 * x + 3 * y) + 0.0075 * side * math.sin(72 * y - 72 * ax)
        )

    def surface(x, y, lift=0.005):
        width, depth = dimensions(y)
        facing = math.sqrt(max(0.011, 1 - (x / width) ** 2))
        z = depth * facing + facing**2 * fold(x, y)
        return (x, y, z + lift)

    # Below the jaw the portrait includes continuous skin, shadow from the
    # chin and the paired neck muscles. Keep every sample within the subject's
    # skin so the collar and hair in the photograph cannot bleed onto the neck.
    plate = np.asarray(m.portrait_image.convert("RGB"), dtype=float)
    height, width = plate.shape[:2]
    center_u, chin_v = m.portrait_uv(0, HEAD_BASE)
    center_x = round(center_u * width)
    neck_rows = np.arange(round((chin_v + 0.008) * height), round((chin_v + 0.12) * height))
    left, right = [], []
    for iy in neck_rows:
        r, g, b = plate[iy].T
        outside = np.flatnonzero(~((r - g > 13) & (g - b > 2) & (r > 78)))
        before, after = outside[outside < center_x], outside[outside > center_x]
        left.append(max(center_x - width * 0.20, (before[-1] + 5) if before.size else 5) / width)
        right.append(
            min(center_x + width * 0.20, (after[0] - 5) if after.size else width - 5) / width
        )

    def neck_uv(x, y):
        u, v = m.portrait_uv(x, y)
        v = np.clip(v, neck_rows[0] / height, neck_rows[-1] / height)
        row = v * height
        # Smooth saturation near the side of the neck avoids a hard projection
        # boundary when the model yaws or the clavicles extend under the shirt.
        limit = np.interp(row, neck_rows, right if u > center_u else left)
        half = max(0.012, abs(limit - center_u))
        u = center_u + half * np.tanh((u - center_u) / half)
        return (u, v)

    def panel(node, material, rows, uv):
        if material == "portrait":
            m.grid(node, material, rows, uv=[[neck_uv(x, y) for x, y, _ in row] for row in rows])
        elif material in weaves:
            m.grid(node, material, rows, uv=uv)
        else:
            m.grid(node, material, rows)

    def repeat_scale(material):
        return 0.155 if weaves.get(material) == "knit" else 0.105

    rows = []
    uv = []
    tile = repeat_scale(outer)
    levels = sorted(set(ys) | set(np.linspace(ys[0], ys[-1], 53)))
    for y in levels:
        width, depth = dimensions(y)
        row = []
        for angle in np.linspace(-math.pi, math.pi, 65):
            x = width * math.sin(angle)
            facing = math.cos(angle)
            z = depth * facing + max(0, facing) ** 2 * fold(x, y)
            row.append((x, y, z))
        rows.append(row)
        uv.append([(u * 13, (1.264 - y) / tile) for u in np.linspace(0, 1, 65)])
    panel("Torso", outer, rows, uv)

    def cloth(mat, xy, lift=0.009):
        # Triangulate strips across width so the cloth follows the chest.
        rows = []
        levels, left, right = zip(*xy, strict=True)
        # Subdivide lengthwise to hug the curved shirt at bust and collarbone.
        samples = sorted(
            set(levels)
            | set(np.linspace(levels[0], levels[-1], max(3, int((levels[-1] - levels[0]) / 0.012))))
        )
        for y in samples:
            rows.append(
                [
                    surface(x, y, lift)
                    for x in np.linspace(np.interp(y, levels, left), np.interp(y, levels, right), 9)
                ]
            )
        tile = repeat_scale(mat)
        panel("Torso", mat, rows, [[(x / tile, -y / tile) for x, y, _ in row] for row in rows])

    def stitch(mat, xy, width=0.004, offset=0.014):
        m.tube("Torso", mat, [surface(x, y, offset) for x, y in xy], [width] * len(xy), 0.45, 5)

    # The neck widens behind the clavicles and at the mastoids under the
    # ears. The front edge of its lowest ring sits inside the shirt chest.
    neck = 0.119 if c.masculine else 0.101
    neck_profile = [
        (1.190, 1.76, 0.112, -0.015),
        (1.210, 1.55, 0.111, -0.015),
        (1.235, 1.34, 0.104, -0.010),
        (1.260, 1.17, 0.102, -0.008),
        (1.284, 1.07, 0.100, -0.008),
        (1.310, 1.02, 0.098, -0.007),
        (1.333, 1.00, 0.099, -0.004),
        (1.359, 1.01, 0.100, -0.001),
        (1.383, 1.05, 0.104, 0.001),
        (1.411, 1.13, 0.109, 0.004),
    ]
    ys_neck, widths, depths, centers = zip(*neck_profile, strict=True)
    rows = []
    for y in np.linspace(1.190, 1.411, 28):
        row = []
        z0 = np.interp(y, ys_neck, centers)
        for angle in np.linspace(-math.pi, math.pi, 49):
            x = neck * np.interp(y, ys_neck, widths) * math.sin(angle)
            face = math.cos(angle)
            z = z0 + np.interp(y, ys_neck, depths) * face
            # Sternocleidomastoid paths run from just behind each ear inwards
            # towards the centre of the clavicles.
            tendon_x = 0.022 + 0.39 * (y - 1.205)
            z += max(face, 0) * 0.004 * math.exp(-(((abs(x) - tendon_x) / 0.016) ** 2))
            if c.masculine:
                z += (
                    max(face, 0)
                    * 0.007
                    * math.exp(-((x / 0.025) ** 2) - ((y - 1.294) / 0.023) ** 2)
                )
            row.append((x, y, z))
        rows.append(row)
    panel("Neck", "portrait", rows, None)
    if c.name in {"hana", "doyun", "isol", "hyeonu"}:
        bottom = 0.75 if school else 0.161
        opening = 0.003 if school else 0.097
        cloth(
            shirt,
            [
                (bottom, -opening, opening),
                (0.91, -0.055 if school else -0.105, 0.055 if school else 0.105),
                (1.17, -0.119, 0.119),
                (1.246, -0.093, 0.093),
                (1.26, -0.071, 0.071),
            ],
            0.0045,
        )

    if c.name in {"isol", "hyeonu"}:
        # The crew-neck undershirt curves away below the throat.
        cloth(
            "portrait",
            [
                (1.207, -0.004, 0.004),
                (1.212, -0.030, 0.030),
                (1.226, -0.054, 0.054),
                (1.251, -0.067, 0.067),
                (1.261, -0.063, 0.063),
            ],
            0.0075,
        )

    def mirrored_cloth(mat, levels, sign, lift):
        cloth(
            mat, [(y, min(a * sign, b * sign), max(a * sign, b * sign)) for y, a, b in levels], lift
        )

    if school:
        light = fabric("lapel", "374054" if c.name == "hana" else "354255", "twill")
        for sign in (-1, 1):
            mirrored_cloth(
                light,
                [
                    (0.755, 0.003, 0.0035),
                    (0.90, 0.046, 0.067),
                    (1.058, 0.083, 0.153),
                    (1.090, 0.092, 0.170),
                    (1.102, 0.095, 0.146),
                    (1.118, 0.098, 0.159),
                    (1.204, 0.098, 0.166),
                    (1.252, 0.075, 0.081),
                ],
                sign,
                0.010,
            )
            stitch(
                "8b8b88",
                [
                    (sign * 0.040, 0.886),
                    (sign * 0.142, 1.058),
                    (sign * 0.158, 1.089),
                    (sign * 0.140, 1.101),
                    (sign * 0.153, 1.119),
                    (sign * 0.158, 1.202),
                ],
                0.0027,
                0.015,
            )
    if c.name == "seorin":
        # Blouse's open neckline and fine pendant are visible above the top button.
        cloth(
            "portrait",
            [
                (1.077, -0.004, 0.004),
                (1.156, -0.054, 0.054),
                (1.214, -0.093, 0.093),
                (1.254, -0.070, 0.070),
            ],
            0.005,
        )
        stitch(
            "bd9460",
            [(-0.051, 1.177), (-0.028, 1.157), (0, 1.148), (0.028, 1.157), (0.051, 1.177)],
            0.0013,
            0.010,
        )
        m.oval("Torso", "cba96b", surface(0, 1.142, 0.011), (0.004, 0.008, 0.002))
    if c.name == "hyeonu":
        # Stand collar wraps the nape, sweeps around the sides of the neck
        # and terminates in two rounded tips above the zipper.
        collar_rows, collar_uv = [], []
        for v in np.linspace(0, 1, 9):
            row = []
            uv = []
            for u in np.linspace(0, 1, 57):
                angle = 0.60 + (2 * math.pi - 1.20) * u
                end = min(1, u * 24, (1 - u) * 24)
                side = (1 - math.cos(angle)) / 2
                x = (0.153 - 0.015 * v) * math.sin(angle)
                y = 1.242 + 0.010 * side + v * (0.043 + 0.028 * side) * (0.76 + 0.24 * end)
                z = (0.115 - 0.016 * v) * math.cos(angle)
                row.append((x, y, z))
                uv.append((u * 7.0, v * 0.62))
            collar_rows.append(row)
            collar_uv.append(uv)
        panel("Torso", outer, collar_rows, collar_uv)
        for sign in (-1, 1):
            mirrored_cloth(
                outer,
                [
                    (0.162, 0.095, 0.113),
                    (0.78, 0.100, 0.125),
                    (1.10, 0.112, 0.147),
                    (1.206, 0.086, 0.158),
                    (1.248, 0.072, 0.107),
                    (1.260, 0.070, 0.083),
                ],
                sign,
                0.009,
            )
    if c.name not in {"jihu", "hyeonu"}:
        color = (
            shirt
            if school
            else fabric("turned-collar", "b5c8df" if c.name == "isol" else "f3ede4", "cotton")
        )
        # A shirt collar has a band around the neck and two fall points on the
        # chest. Its leading edge rises from the throat closure to the nape.
        rows, uv = [], []
        opening_angle = 0.21 if school else 0.68
        for v in np.linspace(0, 1, 5):
            row = []
            for angle in np.linspace(opening_angle, 2 * math.pi - opening_angle, 57):
                facing = math.cos(angle)
                y = 1.251 - 0.040 * max(0, facing) ** 2 + v * (0.031 - 0.009 * max(0, facing))
                rx = neck * (1.34 - 0.12 * v)
                z = (0.118 - 0.008 * v) * facing + 0.018 * max(0, facing) ** 4
                x = rx * math.sin(angle)
                if facing > 0:
                    # The angled band follows the shirt front before turning
                    # over the clavicles; its leading edge must clear both
                    # the chest and the curved throat at each angle.
                    collar_lift = max(0, min(1, facing * 3))
                    under = surface(x, y, 0.013)[2]
                    z += collar_lift * max(0, under - z)
                row.append((x, y, z))
            rows.append(row)
            uv.append([(u * 8, v * 0.38) for u in np.linspace(0, 1, len(row))])
        panel("Torso", color, rows, uv)
        if school:
            cloth(
                "portrait",
                [
                    (1.205, -0.003, 0.003),
                    (1.218, -0.018, 0.018),
                    (1.246, -0.065, 0.065),
                    (1.261, -0.084, 0.084),
                ],
                0.007,
            )
            collar = [
                (1.142, 0.077, 0.078),
                (1.178, 0.041, 0.092),
                (1.203, 0.016, 0.111),
                (1.218, 0.018, 0.121),
                (1.239, 0.049, 0.121),
                (1.257, 0.072, 0.115),
                (1.269, 0.094, 0.106),
            ]
        else:
            collar = [
                (1.132, 0.112, 0.113),
                (1.158, 0.088, 0.122),
                (1.199, 0.066, 0.137),
                (1.222, 0.072, 0.142),
                (1.246, 0.092, 0.134),
                (1.262, 0.104, 0.119),
            ]
        for sign in (-1, 1):
            mirrored_cloth(color, collar, sign, 0.016)
    if c.name in {"hana", "doyun"}:
        if c.name == "hana":
            # Folded burgundy ribbon: the loops curve out of the shirt plane
            # and each cut tail drapes towards the placket.
            ribbon = fabric("ribbon", "702d43", "silk")
            for sign in (-1, 1):
                rows = []
                uv = []
                for v in np.linspace(0, 1, 9):
                    row = []
                    for u in np.linspace(0, 1, 16):
                        x = sign * (0.014 + u * 0.085)
                        y = 1.185 + (v - 0.5) * (0.021 + 0.05 * u) + 0.020 * u
                        lift = (
                            0.025
                            + 0.016 * math.sin(math.pi * u)
                            - 0.009 * math.cos(2 * math.pi * v) * math.sin(math.pi * u)
                        )
                        row.append(surface(x, y, lift))
                    rows.append(row)
                    uv.append([(u, v) for u in np.linspace(0, 1, 16)])
                panel("Torso", ribbon, rows, uv)
                mirrored_cloth(
                    ribbon,
                    [
                        (1.085, 0.045, 0.068),
                        (1.104, 0.030, 0.066),
                        (1.157, 0.018, 0.047),
                        (1.180, 0.009, 0.026),
                    ],
                    sign,
                    0.022,
                )
            m.oval("Torso", "602638", surface(0, 1.185, 0.028), (0.021, 0.024, 0.012))
        else:
            tie = fabric("tie", "35435c", "silk")
            cloth(
                tie,
                [
                    (0.817, -0.001, 0.001),
                    (0.846, -0.033, 0.033),
                    (1.161, -0.013, 0.014),
                    (1.185, -0.017, 0.018),
                ],
                0.023,
            )
            cloth(
                tie, [(1.160, -0.012, 0.012), (1.186, -0.025, 0.025), (1.200, -0.021, 0.021)], 0.029
            )
            for y in (0.89, 0.956, 1.024, 1.090):
                half = float(np.interp(y, [0.846, 1.16], [0.033, 0.013]))
                stitch("a4acb9", [(-half * 0.9, y), (0.88 * half, y + 0.019)], 0.0022, 0.029)
                stitch(
                    "737e93", [(-half * 0.9, y + 0.009), (0.88 * half, y + 0.028)], 0.0011, 0.029
                )
        for y in (0.57, 0.70):
            m.oval("Torso", "ab967d", surface(0.018, y, 0.014), (0.011, 0.011, 0.003))
        # Bound school blazer pockets.
        for sign in (-1, 1):
            stitch("596176", [(sign * 0.14, 0.63), (sign * 0.241, 0.644)], 0.0045)
    elif c.name == "jihu":
        # Soft ribbed knit, with raglan shoulders and a cream undershirt.
        ribs = fabric("neck-ribbing", "b7ab97", "knit")
        rows, uv = [], []
        for v in np.linspace(0, 1, 6):
            row = []
            for angle in np.linspace(-math.pi, math.pi, 65):
                face = max(0, math.cos(angle))
                y = 1.241 - 0.045 * face**2 + v * (0.021 + 0.005 * face)
                rx = neck * (1.54 - 0.22 * v)
                rz = 0.119 - 0.008 * v + face**3 * 0.021
                row.append((rx * math.sin(angle), y, rz * math.cos(angle)))
            rows.append(row)
            uv.append([(u * 8.0, v * 0.26) for u in np.linspace(0, 1, len(row))])
        panel("Torso", ribs, rows, uv)
        cloth(
            "portrait",
            [
                (1.211, -0.005, 0.005),
                (1.219, -0.039, 0.039),
                (1.239, -0.095, 0.095),
                (1.259, -0.114, 0.114),
            ],
            0.007,
        )
        for sign in (-1, 1):
            stitch(
                "b0a58e",
                [
                    (sign * 0.125, 1.235),
                    (sign * 0.182, 1.188),
                    (sign * 0.240, 1.145),
                    (sign * 0.290, 1.080),
                ],
                0.0024,
                0.004,
            )
        for j in range(-20, 21):
            x = j * 0.012
            stitch("b6aa95", [(x, 0.169), (x + 0.001, 0.202), (x, 0.233)], 0.0015, 0.002)
    else:
        if c.name in {"isol", "seorin"}:
            x = 0.123 if c.name == "isol" else 0
            placket = fabric("placket", "98b1c9" if c.name == "isol" else "e9e2d7", "cotton")
            cloth(
                placket,
                [
                    (0.164, x - 0.008, x + 0.009),
                    (0.81, x - 0.011, x + 0.011),
                    (1.087, x - 0.007, x + 0.008),
                ],
                0.011,
            )
            for y in (0.39, 0.56, 0.73, 0.90, 1.063):
                m.oval("Torso", "d3cec1", surface(x, y, 0.014), (0.008, 0.008, 0.003))
                for sign in (-1, 1):
                    m.oval(
                        "Torso",
                        "96958e",
                        surface(x + sign * 0.0023, y, 0.017),
                        (0.0011, 0.0015, 0.0008),
                        8,
                        6,
                    )
            if c.name == "isol":
                pocket = fabric("shirt-pocket", "9db7d0", "cotton")
                cloth(
                    pocket,
                    [(0.899, 0.163, 0.168), (0.919, 0.118, 0.213), (1.006, 0.115, 0.219)],
                    0.007,
                )
                stitch("b6c9dc", [(0.117, 0.996), (0.217, 0.996)], 0.0019, 0.012)
        if c.name == "hyeonu":
            for sign in (-1, 1):
                stitch(
                    "89918d",
                    [(sign * 0.108, 0.34), (sign * 0.122, 0.81), (sign * 0.112, 1.18)],
                    0.0035,
                    0.021,
                )
    hand_image, nail_colour = hand_skin_swatch(
        m.portrait_image, m.portrait_uv(0.088, HEAD_BASE + 0.135)
    )
    hand_mat = m.texture("HandSkin", hand_image)
    for side, sgn in (("L", 1), ("R", -1)):
        top = np.array([sgn * 0.300 * broad, 1.154, 0])
        elbow = np.array([sgn * 0.391 * broad, 0.785, 0.004])
        wrist = np.array([sgn * 0.411 * broad, 0.477, 0.066])
        m.pivot("UpperArm" + side, top, "Torso")
        m.pivot("Forearm" + side, elbow, "UpperArm" + side)
        m.pivot("Hand" + side, wrist, "Forearm" + side)

        def arm(node, mat, lower, upper, radii):
            shoulder = node.startswith("UpperArm")
            origins, widths = zip(*radii, strict=True)
            rows = []
            uv = []
            # Cut sleeves have a subtle spiral at the elbow and compression
            # folds around the cuff. Rounded caps stay covered when the joint bends.
            for t in sorted(set(origins) | set(np.linspace(origins[0], origins[-1], 26))):
                x, y, z = lower * (1 - t) + upper * t
                radius = np.interp(t, origins, widths)
                if shoulder:
                    # The sleeve cap turns in under the sloping shoulder rather
                    # than forming a second round peak above the acromion.
                    cap = np.clip((t - 0.77) / 0.42, 0, 1)
                    x -= sgn * 0.065 * cap**1.7
                    y -= 0.028 * cap**1.3
                row = []
                for angle in np.linspace(-math.pi, math.pi, 33):
                    twist = math.sin(5 * angle + 2 * t) * 0.023
                    folds = (
                        0.046
                        * math.sin(29 * t + 2 * math.sin(angle))
                        * (
                            math.exp(-(((t - 0.19) / 0.24) ** 2))
                            + 0.5 * math.exp(-(((t - 0.83) / 0.16) ** 2))
                        )
                    )
                    r = radius * (1 + slack * (folds + twist))
                    row.append((x + r * math.sin(angle), y, z + r * 0.94 * math.cos(angle)))
                rows.append(row)
                uv.append([(u * 4.5, -y / repeat_scale(mat)) for u in np.linspace(0, 1, 33)])
            panel(node, mat, rows, uv)

        arm(
            "UpperArm" + side,
            outer,
            elbow,
            top,
            [
                # Round the elbow volume around the joint so the rotating
                # cuff-facing side has a continuous silhouette at full lift.
                (-0.21, 0.003),
                (-0.19, 0.032),
                (-0.15, 0.054),
                (-0.09, 0.070),
                (0, 0.079),
                (0.22, 0.082),
                (0.61, 0.092),
                (0.9, 0.103),
                (1, 0.101),
                (1.08, 0.088),
                (1.14, 0.062),
                (1.185, 0.031),
                (1.20, 0.002),
            ],
        )
        arm(
            "Forearm" + side,
            outer,
            wrist,
            elbow,
            [
                (-0.025, 0.056),
                (0.06, 0.063),
                (0.25, 0.06),
                (0.63, 0.075),
                (0.94, 0.081),
                (1.04, 0.077),
                (1.10, 0.066),
                (1.17, 0.046),
                (1.21, 0.020),
                (1.22, 0.003),
            ],
        )
        cuff = (
            fabric("cuff", "afa28d", "knit")
            if c.name == "jihu"
            else outer
            if c.name == "hyeonu"
            else shirt
            if school
            else outer
        )
        cuff_len = 0.10 if c.name == "jihu" else 0.055
        arm(
            "Forearm" + side,
            cuff,
            wrist,
            elbow,
            [(-0.052, 0.052), (-0.012, 0.055), (cuff_len, 0.058), (cuff_len + 0.009, 0.054)],
        )
        wx, wy, wz = wrist
        # Metacarpals fan from a narrower wrist into the knuckles. Each finger
        # starts inside the palm and tapers past two individual joints.
        hand_width = 1.04 if c.masculine else 0.92
        m.loft(
            "Hand" + side,
            hand_mat,
            [
                (wx, wy - 0.137, wz + 0.003, 0.036 * hand_width, 0.014),
                (wx, wy - 0.119, wz, 0.044 * hand_width, 0.021),
                (wx, wy - 0.092, wz - 0.003, 0.049 * hand_width, 0.025),
                (wx, wy - 0.068, wz - 0.004, 0.043 * hand_width, 0.027),
                (wx, wy - 0.032, wz - 0.002, 0.034 * hand_width, 0.023),
                (wx, wy + 0.006, wz, 0.035 * hand_width, 0.022),
            ],
            24,
        )
        for k, length in enumerate((0.076, 0.081, 0.074, 0.059)):
            x = wx + sgn * (k - 1.5) * 0.020 * hand_width
            y = wy - 0.122 + (0.004 if k >= 2 else 0)
            digit = ("Index", "Middle", "Ring", "Pinky")[k] + side
            m.pivot(digit, (x, y, wz), "Hand" + side)
            radius = (0.0118 - 0.00065 * k) * hand_width
            joints = [
                (x, y, wz),
                (x, y - 0.015, wz + 0.001),
                (x + sgn * 0.001, y - length * 0.44, wz + 0.002),
                (x, y - length * 0.65, wz + 0.004),
                (x - sgn * 0.002, y - length * 0.86, wz + 0.009),
                (x - sgn * 0.003, y - length * 0.97, wz + 0.012),
                (x - sgn * 0.003, y - length, wz + 0.0125),
            ]
            m.tube(
                digit,
                hand_mat,
                joints,
                [radius * f for f in (1, 1.04, 0.91, 0.90, 0.74, 0.65, 0.20)],
                0.83,
                10,
            )
            m.oval(
                digit,
                nail_colour,
                (x - sgn * 0.002, y - length * 0.83, wz + 0.0145),
                (radius * 0.56, length * 0.075, 0.0015),
                12,
                6,
            )
        m.pivot("Thumb" + side, (wx - sgn * 0.026, wy - 0.053, wz + 0.006), "Hand" + side)
        m.tube(
            "Thumb" + side,
            hand_mat,
            [
                (wx - sgn * 0.026, wy - 0.053, wz + 0.006),
                (wx - sgn * 0.056, wy - 0.096, wz + 0.018),
                (wx - sgn * 0.065, wy - 0.125, wz + 0.031),
            ],
            [0.018, 0.014, 0.006],
            0.90,
        )

        # Cylindrical local UVs keep all joints covered through wrist and
        # individual digit rotations. Palm folds and finger folds occupy
        # separate halves of the same skin atlas.
        for part in ("Hand", "Index", "Middle", "Ring", "Pinky", "Thumb"):
            verts, _, uv = m.parts[part + side][hand_mat]
            pos = np.asarray(verts)
            x, y, z = pos.T
            mid_x = (x.min() + x.max()) * 0.5
            mid_z = (z.min() + z.max()) * 0.5
            t = np.arctan2((x - mid_x) / max(np.ptp(x), 0.001), (z - mid_z) / max(np.ptp(z), 0.001))
            u = 0.5 + (0.47 / np.pi) * t
            v = 0.04 + 0.92 * (y.max() - y) / max(np.ptp(y), 0.001)
            uv.extend(np.column_stack(((u + (part != "Hand")) * 0.5, v)).tolist())


def generate(c, destination=None):
    m = Model()
    m.pivot("Cast", (0, 0, 0))
    m.pivot("Torso", (0, 0.56, 0), "Cast")
    m.pivot("Neck", (0, 1.248, 0), "Torso")
    m.pivot("Head", (0, HEAD_BASE + 0.062, 0.01), "Neck")
    # A uniform, chin-centered head scale preserves facial fit and joint registration.
    head_scale = 0.94 if c.name in ("hana", "doyun") else 0.90
    m.nodes[m.index["Head"]]["scale"] = [head_scale] * 3
    add_fitted_face(m, c, ROOT / "assets/cast3d", HEAD_BASE)
    outfit(m, c)
    add_hair(m, c, HEAD_BASE)
    m.save((destination or OUTPUT) / (c.name + ".glb"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("characters", nargs="*", help="Cast IDs, defaults to the complete cast")
    args = parser.parse_args()
    names = {c.name: c for c in CAST}
    if missing := set(args.characters).difference(names):
        parser.error(f"Unknown cast IDs: {sorted(missing)}")
    cast = [names[n] for n in args.characters] if args.characters else CAST
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="cast-modeling-", dir=args.output.parent) as work:
        seed = Path(work).resolve()
        authored = seed / "authored"
        for actor in cast:
            generate(actor, seed)
        subprocess.run(
            [
                "blender",
                "-b",
                "--factory-startup",
                "--python-exit-code",
                "1",
                "-P",
                str(ROOT / "scripts/model_cast_blender.py"),
                "--",
                "--input",
                str(seed),
                "--output",
                str(authored),
                *(actor.name for actor in cast),
            ],
            check=True,
        )
        # Keep the previous cast intact until every requested model has
        # finished authoring. Each replacement stays on the same filesystem.
        for actor in cast:
            filename = actor.name + ".glb"
            (authored / filename).replace(args.output / filename)


if __name__ == "__main__":
    main()
