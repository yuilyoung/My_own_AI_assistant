"""Fit the CC0 MakeHuman hm08 anatomy and MPFB weights in the Blender authoring scene."""

import gzip
import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ASSETS = Path(__file__).resolve().parents[1] / "assets" / "cast3d"
SOURCE = ASSETS / "makehuman"
DIGITS = ("Thumb", "Index", "Middle", "Ring", "Pinky")


@lru_cache(maxsize=1)
def base_mesh():
    vertices, groups = [], defaultdict(list)
    group = ""
    with gzip.open(SOURCE / "hm08.obj.gz", "rt", encoding="ascii") as source:
        for line in source:
            if line.startswith("v "):
                vertices.append(tuple(map(float, line.split()[1:])))
            elif line.startswith("g "):
                group = line.split()[1]
            elif line.startswith("f ") and (group == "body" or group.startswith("joint-")):
                groups[group].append([int(c.split("/")[0]) - 1 for c in line.split()[1:]])
    with gzip.open(SOURCE / "weights.default.json.gz", "rt") as source:
        weights = json.load(source)["weights"]
    return np.array(vertices), groups, weights


def character_mesh(character):
    neutral, groups, weights = base_mesh()
    vertices = neutral.copy()
    sex = "female" if character in {"hana", "isol", "seorin"} else "male"
    teen = character in {"hana", "doyun"}
    older = character in {"seorin", "hyeonu"}
    secondary = 0.25 if teen else 0.15 if older else 0.0
    for age, fraction in (("young", 1 - secondary), ("child" if teen else "old", secondary)):
        if fraction:
            target = np.loadtxt(SOURCE / f"asian-{sex}-{age}.target.gz")
            vertices[target[:, 0].astype(int)] += fraction * target[:, 1:]
    joints = {
        name[6:]: vertices[np.unique(faces)].mean(axis=0)
        for name, faces in groups.items()
        if name.startswith("joint-")
    }
    return vertices, np.array(groups["body"]), joints, weights


def blender_xyz(points):
    """MakeHuman and the stage both use Y-up, facing +Z. Blender uses Z-up."""
    points = np.asarray(points)
    return points[..., [0, 2, 1]] * (1, -1, 1)


def mesh_subset(name, vertices, faces):
    indices, compact = np.unique(faces, return_inverse=True)
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices[indices].tolist(), [], compact.reshape(faces.shape).tolist())
    mesh.update()
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    return mesh, indices


def opening_profile(character):
    if character in {"hana", "doyun"}:
        return [(1.199, 0), (1.217, 0.024), (1.242, 0.067), (1.265, 0.104), (1.33, 0.123)]
    if character == "seorin":
        return [(1.078, 0), (1.149, 0.050), (1.211, 0.090), (1.257, 0.110), (1.33, 0.125)]
    if character == "jihu":
        return [(1.205, 0), (1.213, 0.051), (1.233, 0.096), (1.262, 0.121), (1.33, 0.129)]
    return [(1.202, 0), (1.213, 0.044), (1.232, 0.079), (1.262, 0.108), (1.33, 0.119)]


def cut_shirt_opening(torso, character):
    """Cut the fabric itself and preserve its UVs along the V/crew neckline."""
    profile = opening_profile(character)
    heights, widths = zip(*profile, strict=True)
    origin = torso.matrix_world.translation
    bm = bmesh.new()
    bm.from_mesh(torso.data)
    cloth = {
        i
        for i, mat in enumerate(torso.data.materials)
        if mat and mat.name.split(".")[0] in {character + "-outerwear", character + "-shirt"}
    }
    overlays = {
        i for i, mat in enumerate(torso.data.materials) if mat and mat.name.startswith("portrait")
    }
    # The photographic chest overlay was used by the seed to cover its
    # closed shirt front. The cropped anatomical skin replaces that overlay.
    bmesh.ops.delete(
        bm, geom=[f for f in bm.faces if f.material_index in overlays], context="FACES"
    )
    for (h0, w0), (h1, w1) in zip(profile[:-1], profile[1:], strict=True):
        for side in (-1, 1):
            affected = [
                f
                for f in bm.faces
                if f.material_index in cloth
                and any(
                    abs(v.co.x) < 0.17
                    and v.co.y < 0.04
                    and h0 - 0.065 < v.co.z + origin.z < h1 + 0.065
                    for v in f.verts
                )
            ]
            geom = list(
                set(affected)
                | {e for f in affected for e in f.edges}
                | {v for f in affected for v in f.verts}
            )
            bmesh.ops.bisect_plane(
                bm,
                geom=geom,
                dist=1.0e-6,
                plane_co=(side * w0, 0, h0 - origin.z),
                plane_no=(side, 0, -(w1 - w0) / (h1 - h0)),
            )
    erase = []
    for f in bm.faces:
        if f.material_index in cloth:
            p = f.calc_center_median()
            h = p.z + origin.z
            if p.y < 0.026 and h > heights[0] and abs(p.x) < np.interp(h, heights, widths):
                erase.append(f)
    bmesh.ops.delete(bm, geom=erase, context="FACES")
    bm.to_mesh(torso.data)
    bm.free()
    torso.data.update()


def cut_neck(mesh, character):
    # The upper cut follows the underside of the jaw to the back of the skull.
    bm = bmesh.new()
    bm.from_mesh(mesh)
    # The fixed garments cover the outer shoulders. Tailor the underlying
    # skin to the opening and a seam allowance; a hidden clavicle patch
    # cannot break through the shoulder when the character turns.
    school = character in {"hana", "doyun"}
    half = 0.126 if school else 0.140
    slope = 0.82 if school else 0.64
    for point, normal in (
        ((0, 0, 1.061), (0, 0, -1)),
        ((0, -0.09, 1.345), (0, -0.37, 1)),
        ((half, 0, 1.24), (1, 0, -slope)),
        ((-half, 0, 1.24), (-1, 0, -slope)),
    ):
        bmesh.ops.bisect_plane(
            bm,
            geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
            plane_co=point,
            plane_no=normal,
            clear_outer=True,
            dist=0.00001,
        )
    bm.to_mesh(mesh)
    bm.free()


def subdivide(obj):
    modifier = obj.modifiers.new("Tailored anatomical surface", "SUBSURF")
    modifier.levels = 1
    modifier.uv_smooth = "PRESERVE_BOUNDARIES"
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=modifier.name)


def fit_neck(character, source, faces, joints):
    neck = bpy.data.objects["Neck"]
    torso = bpy.data.objects["Torso"]
    shoulder = bpy.data.objects["UpperArmL"].matrix_world.translation
    # Register the shoulder centres, jaw and clavicles to the individual rig.
    sx = abs(shoulder.x / joints["l-shoulder"][0]) * 0.89
    sy = (1.344 - shoulder.z) / (joints["jaw"][1] - joints["l-shoulder"][1])
    sz = 0.152 / (joints["jaw"][2] - joints["neck"][2])
    stage = source * (sx, sy, sz)
    stage[:, 1] += shoulder.z - sy * joints["l-shoulder"][1]
    stage[:, 2] += 0.006 - sz * joints["neck"][2]
    # Gather quads around the cut with room for the bisect modifier to
    # generate a smooth jaw loop independent of source edge directions.
    centres = stage[faces].mean(axis=1)
    include = (centres[:, 1] > 1.015) & (centres[:, 1] < 1.46) & (abs(centres[:, 0]) < 0.44)
    mesh, _ = mesh_subset("MakeHuman neck and clavicles", blender_xyz(stage), faces[include])
    cut_neck(mesh, character)
    material = neck.data.materials[0]
    origin = neck.matrix_world.translation.copy()
    neck.data = mesh
    mesh.materials.append(material)
    # Register the lower throat inside the exact shirt silhouette. Retain the
    # unmodified topology of the sternocleidomastoids and the nape above it.
    cut_shirt_opening(torso, character)
    bpy.context.view_layer.update()
    tree = BVHTree.FromObject(torso, bpy.context.evaluated_depsgraph_get())
    torso_origin = torso.matrix_world.translation
    coat_pts = np.array(
        [
            tuple(torso.matrix_world @ torso.data.vertices[i].co)
            for polygon in torso.data.polygons
            if "outerwear" in torso.data.materials[polygon.material_index].name
            for i in polygon.vertices
        ]
    )
    sections = np.arange(0, 0.32, 0.005)
    heights = np.array(
        [coat_pts[abs(abs(coat_pts[:, 0]) - x) < 0.009, 2].max(initial=1.10) for x in sections]
    )
    heights_open, widths_open = zip(*opening_profile(character), strict=True)
    for vertex in mesh.vertices:
        p = vertex.co
        edge = np.clip((abs(p.x) - 0.071) / 0.065, 0, 1)
        if p.z < 1.30:
            top = np.interp(abs(p.x), sections, heights) - 0.014
            p.z -= edge * max(0, p.z - top)
        if p.z < 1.271:
            # Bare skin inside the cut V/crew opening retains its actual
            # anatomical depth. A ray through this area can hit the back
            # lining; that wall can never constrain the anterior throat.
            height_blend = float(np.clip((1.271 - p.z) / 0.027, 0, 1))
            half_open = np.interp(p.z, heights_open, widths_open)
            coverage = float(np.clip((abs(p.x) - half_open - 0.003) / 0.014, 0, 1))
            if p.z < heights_open[0]:
                coverage = max(coverage, float(np.clip((heights_open[0] - p.z) / 0.017, 0, 1)))
            if p.y < -0.001 and coverage > 0:
                front, normal, _, _ = tree.ray_cast(
                    Vector((p.x, -0.70, p.z)) - torso_origin, Vector((0, 1, 0))
                )
                if front is not None and normal.y < -0.05 and front.y + torso_origin.y < -0.012:
                    # Inward-only easing under fabric, fading over the seam
                    # allowance rather than snapping a row to the cloth.
                    target = front.y + torso_origin.y + 0.006
                    p.y += height_blend * coverage * max(0, target - p.y)
            elif p.y > 0.001:
                back, normal, _, _ = tree.ray_cast(
                    Vector((p.x, 0.70, p.z)) - torso_origin, Vector((0, -1, 0))
                )
                if back is not None and normal.y > 0.05 and back.y + torso_origin.y > 0.012:
                    p.y -= height_blend * max(0, p.y - back.y - torso_origin.y + 0.003)
    # Project the same original photographic skin as the face, limiting the
    # sampling band to the neck. Crop the photographic collar out of the UVs.
    raw = json.loads((ASSETS / "portrait-fit.json").read_text())[character]
    ref = np.asarray(raw["points"])
    cu = (ref[234, 0] + ref[454, 0]) * 0.5
    chin = ref[152, 1]
    scale = 0.838 if character in {"hana", "isol", "seorin"} else 0.855
    texture = mesh.uv_layers.new()
    for loop in mesh.loops:
        p = mesh.vertices[loop.vertex_index].co
        v = np.clip(chin - (p.z - 1.325) / scale, chin + 0.007, chin + 0.098)
        # School-shirt points approach the centre below the jaw. Restrict
        # side sampling as the neck widens towards those lapels.
        width = np.interp(v - chin, (0.007, 0.098), (0.096, 0.040))
        u = cu + width * np.tanh(p.x / scale / width)
        texture.data[loop.index].uv = (u, 1 - v)
    for vertex in mesh.vertices:
        vertex.co -= origin
    mesh.update()
    subdivide(neck)


def hand_weights(weights, side, count):
    # Source finger phalanges are merged into the runtime's five independently
    # animated fingers. MPFB's original knuckle-to-palm blends are retained.
    result = np.zeros((count, 6))
    for name, values in weights.items():
        if not name.endswith("." + side):
            continue
        if name.startswith("finger"):
            joint = int(name[6])
        elif name.startswith(("metacarpal", "wrist")):
            joint = 0
        else:
            continue
        values = np.asarray(values)
        result[values[:, 0].astype(int), joint] += values[:, 1]
    return result


def fit_hand(character, side, source, faces, joints, weights):
    socket = bpy.data.objects["Hand" + side]
    skin = socket.data.materials[0]
    sign = 1 if side == "L" else -1
    mirror = np.array((sign, 1, 1))

    def marker(name):
        return joints[side.lower() + "-" + name] * mirror

    wrist = marker("hand")
    knuckles = np.array([marker(f"finger-{i}-1") for i in range(1, 6)])
    length = knuckles[1:].mean(axis=0) - wrist
    length /= np.linalg.norm(length)
    across = knuckles[-1] - knuckles[1]
    across -= length * (across @ length)
    across /= np.linalg.norm(across)
    normal = np.cross(length, across)
    width = 0.065 if character in {"hana", "isol", "seorin"} else 0.073
    scales = np.array(
        (
            width / ((knuckles[-1] - knuckles[1]) @ across),
            -0.122 / ((knuckles[2] - wrist) @ length),
            -0.098,
        )
    )
    basis = np.column_stack((across, length, normal))

    def local(points):
        return ((points - wrist) @ basis) * scales * mirror

    stage = local(source * mirror)
    influence = hand_weights(weights, side, len(source))
    centres = stage[faces].mean(axis=1)
    mask = (
        (centres[:, 1] < 0.032)
        & (centres[:, 1] > -0.32)
        & (influence[faces].sum(axis=(1, 2)) > 0.13)
    )
    # Rest pose is a hanging hand with a lightly flexed distal arc.
    mesh, ids = mesh_subset(
        "MakeHuman articulated hand " + side, blender_xyz(stage), faces[mask, ::-1]
    )
    skin_uv = mesh.uv_layers.new()
    for loop in mesh.loops:
        i = ids[loop.vertex_index]
        x, y, _ = stage[i]
        finger = int(np.argmax(influence[i]))
        if finger:
            middle = local(knuckles[finger - 1])
            u = np.clip(0.5 + (x - middle[0]) * 17, 0.025, 0.975)
            v = np.clip(0.12 + (middle[1] - y) * 7.8, 0.02, 0.98)
            u = 0.50 + u * 0.5
        else:
            u = 0.5 * np.clip(0.50 + sign * x * 8.5, 0.02, 0.98)
            v = np.clip(0.05 - y * 6.6, 0.02, 0.98)
        skin_uv.data[loop.index].uv = (u, 1 - v)
    mesh.materials.append(skin)
    # The glove is a single connected mesh. The original wrist socket stays
    # the public animation target; a true skin replaces separate rigid digits.
    for digit in DIGITS:
        old = bpy.data.objects.get(digit + side)
        if old:
            bpy.data.objects.remove(old, do_unlink=True)
    socket.data = bpy.data.meshes.new("Wrist socket " + side)
    armature = bpy.data.armatures.new("MakeHuman finger joints " + side)
    rig = bpy.data.objects.new("HandRig" + side, armature)
    bpy.context.collection.objects.link(rig)
    rig.parent = socket
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    names = ["Palm" + side] + [digit + side for digit in DIGITS]
    palm = None
    for index, name in enumerate(names):
        bone = armature.edit_bones.new(name)
        base = np.zeros(3) if index == 0 else blender_xyz(local(knuckles[index - 1]))
        # Collinear rest axes match the existing glTF Y-up rotation contract.
        bone.head = base.tolist()
        bone.tail = (base + (0, 0, 0.023)).tolist()
        if palm:
            bone.parent = palm
        else:
            palm = bone
    bpy.ops.object.mode_set(mode="OBJECT")
    hand = bpy.data.objects.new("AnatomicalHand" + side, mesh)
    bpy.context.collection.objects.link(hand)
    hand.parent = rig
    mapped = influence[ids].copy()
    mapped[:, 0] += np.maximum(0, 1 - mapped.sum(axis=1))
    mapped /= np.maximum(mapped.sum(axis=1, keepdims=True), 1e-9)
    for column, name in enumerate(names):
        group = hand.vertex_groups.new(name=name)
        for index in np.flatnonzero(mapped[:, column] > 0.00001):
            group.add([int(index)], float(mapped[index, column]), "REPLACE")
    subdivide(hand)
    skinning = hand.modifiers.new("MPFB finger weights", "ARMATURE")
    skinning.object = rig


def refine_body(character):
    """Model the selected MakeHuman anatomy within an imported cast seed scene."""
    source, faces, joints, weights = character_mesh(character)
    bpy.context.view_layer.update()
    fit_neck(character, source, faces, joints)
    for side in ("L", "R"):
        fit_hand(character, side, source, faces, joints, weights)
    bpy.context.view_layer.update()
