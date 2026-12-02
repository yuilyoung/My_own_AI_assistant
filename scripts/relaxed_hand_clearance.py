"""Fit near-thigh hand clearance on evaluated, skinned meshes using Blender.

The cast's neutral gesture brings the hands inward from their anatomical bind
position. Its fingertips can pass through the trousers. Rotate only the affected
forearm about the character's forward axis, by the least angle that clears the
actual clothes. Hands raised or reaching clear of the trousers keep their keys.
"""

import math

import numpy as np
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree

# Three millimetres leaves a slight air gap while a hand hangs beside cloth.
GAP = 0.003
FORWARD = Vector((0, 0, 1))


def _attribute(doc, index):
    accessor = doc.header["accessors"][index]
    view = doc.header["bufferViews"][accessor["bufferView"]]
    components = {"SCALAR": 1, "VEC3": 3, "VEC4": 4, "MAT4": 16}[accessor["type"]]
    dtype = np.dtype({5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[accessor["componentType"]])
    result = np.ndarray(
        (accessor["count"], components),
        dtype=dtype,
        buffer=doc.bytes,
        offset=doc.offset + view.get("byteOffset", 0) + accessor.get("byteOffset", 0),
        strides=(view.get("byteStride", components * dtype.itemsize), dtype.itemsize),
    )
    if accessor.get("normalized") and np.issubdtype(dtype, np.integer):
        return result.astype(float) / np.iinfo(dtype).max
    return result


def _geometry(rig, mesh_name, aliases, actor):
    meshes = rig.header["meshes"]
    mesh = next((m for m in meshes if m.get("name") == mesh_name), None)
    if mesh is None:
        # Blender may rename mesh datablocks on reimport. The clothing object
        # name includes the actual garment (such as school trousers or denim).
        candidates = [
            meshes[n["mesh"]]
            for n in rig.nodes
            if "skin" in n
            and "mesh" in n
            and any(
                token in (n.get("name", "") + " " + meshes[n["mesh"]].get("name", "")).lower()
                for token in aliases
            )
        ]
        if len(candidates) != 1:
            raise ValueError(
                f"{actor}: unable to identify skinned {mesh_name!r} for hand clearance"
            )
        mesh = candidates[0]
    positions, joints, weights, faces = [], [], [], []
    count = 0
    for primitive in mesh["primitives"]:
        attributes = primitive["attributes"]
        points = _attribute(rig, attributes["POSITION"])
        positions.append(points)
        joints.append(_attribute(rig, attributes["JOINTS_0"]))
        weights.append(_attribute(rig, attributes["WEIGHTS_0"]))
        faces.append(_attribute(rig, primitive["indices"]).astype(np.int32).reshape(-1, 3) + count)
        count += len(points)
    points = np.concatenate(positions)
    return (
        np.column_stack((points, np.ones(len(points)))),
        np.concatenate(joints),
        np.concatenate(weights),
        np.concatenate(faces),
    )


def _skin(points, joint_ids, weights, palette):
    result = np.zeros((len(points), 3))
    for column in range(weights.shape[1]):
        matrices = palette[joint_ids[:, column], :3]
        result += weights[:, column, None] * np.einsum("nij,nj->ni", matrices, points)
    return result


def _matrix(node):
    if "matrix" in node:
        return Matrix(np.reshape(node["matrix"], (4, 4)).T)
    q = node.get("rotation", (0, 0, 0, 1))
    return Matrix.LocRotScale(
        Vector(node.get("translation", (0, 0, 0))),
        Quaternion((q[3], *q[:3])),
        Vector(node.get("scale", (1, 1, 1))),
    )


def _distance(tree, points):
    minimum = math.inf
    for vector in points:
        q = Vector(vector)
        point, normal, _, distance = tree.find_nearest(q)
        if (q - point).dot(normal) < 0:
            distance = -distance
        minimum = min(minimum, distance)
    return minimum


def _least_angle(tree, hand, origin, side):
    start = _distance(tree, hand)
    # Avoid modifying already-clear float32 keys for a submillimetre difference.
    if start >= GAP - 0.00005:
        return 0.0
    relative = hand - origin

    def rotated(angle):
        c, s = math.cos(angle), side * math.sin(angle)
        x = c * relative[:, 0] - s * relative[:, 1]
        y = s * relative[:, 0] + c * relative[:, 1]
        return np.column_stack((x, y, relative[:, 2])) + origin

    # Estimate the first feasible angle from the hand's lever arm.
    reach = max(0.10, -np.percentile(relative[:, 1], 15))
    upper = max(math.radians(0.5), 1.18 * (GAP - start) / reach)
    limit = math.radians(14.0)
    upper = min(upper, limit)
    while _distance(tree, rotated(upper)) < GAP and upper < limit:
        upper = min(1.5 * upper, limit)
    lo = 0.0
    for _ in range(7):
        middle = 0.5 * (lo + upper)
        if _distance(tree, rotated(middle)) >= GAP:
            upper = middle
        else:
            lo = middle
    return side * upper


def apply_relaxed_clearance(rig, dest, actor):
    """Write absolute forearm quaternions into the matching destination tracks."""
    skin = rig.header["skins"][0]
    joint_nodes = skin["joints"]
    names = [rig.nodes[i]["name"] for i in joint_nodes]
    ibm = _attribute(rig, skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)
    body, ids, weights, _ = _geometry(
        rig, "MakeHuman continuous anatomical body", ("anatomical body",), actor
    )
    cloth, cloth_joints, cloth_weights, triangles = _geometry(
        rig, "Straight indigo jeans", ("trouser", "jeans", "slacks", "denim leg"), actor
    )
    # Merge vertices split for UV seams, preserving each finger's outer surface.
    hand_cloud = {}
    for suffix in ("L", "R"):
        hand_bones = [
            i
            for i, n in enumerate(names)
            if n.endswith("." + suffix)
            and n.startswith(("Hand.", "Thumb", "Index", "Middle", "Ring", "Pinky"))
        ]
        mask = (np.isin(ids, hand_bones) * weights).sum(axis=1) > 0.8
        ix = np.flatnonzero(mask)
        _, unique = np.unique(np.round(body[ix, :3] / 0.006), axis=0, return_index=True)
        ix = ix[unique]
        hand_cloud[suffix] = body[ix], ids[ix], weights[ix]
    rest = [_matrix(node) for node in rig.nodes]
    basis = [m.decompose() for m in rest]
    triangles = triangles.tolist()
    for clip in dest.header["animations"]:
        targets = {}
        for channel in clip["channels"]:
            name = dest.nodes[channel["target"]["node"]]["name"]
            key = rig.ids[name], channel["target"]["path"]
            targets[key] = dest.array(clip["samplers"][channel["sampler"]]["output"])
        length = len(next(iter(targets.values())))
        for frame in range(length):
            local = rest.copy()
            for node in joint_nodes:
                p, q, s = basis[node]
                if (node, "translation") in targets:
                    p = Vector(targets[node, "translation"][frame])
                if (node, "rotation") in targets:
                    value = targets[node, "rotation"][frame]
                    q = Quaternion((value[3], *value[:3]))
                local[node] = Matrix.LocRotScale(p, q, s)
            world = {}

            def matrix(node):
                if node not in world:
                    parent = rig.parents.get(node)
                    world[node] = local[node] if parent is None else matrix(parent) @ local[node]
                return world[node]

            palette = np.array([matrix(i) for i in joint_nodes]) @ ibm
            clothing = _skin(cloth, cloth_joints, cloth_weights, palette)
            low, high = clothing.min(axis=0) - 0.006, clothing.max(axis=0) + 0.006
            tree = None
            for suffix, cloud in hand_cloud.items():
                hand = _skin(*cloud, palette)
                if np.any(hand.min(axis=0) > high) or np.any(hand.max(axis=0) < low):
                    continue
                if tree is None:
                    tree = BVHTree.FromPolygons(clothing, triangles, all_triangles=True)
                joint = rig.ids["Forearm." + suffix]
                origin = matrix(joint).translation
                side = (
                    1
                    if matrix(rig.ids["UpperArm." + suffix]).translation.x
                    > matrix(rig.ids["Hips"]).translation.x
                    else -1
                )
                angle = _least_angle(tree, hand, np.array(origin), side)
                if angle:
                    parent = matrix(rig.parents[joint]).to_quaternion()
                    q = (
                        parent.inverted()
                        @ Quaternion(FORWARD, angle)
                        @ matrix(joint).to_quaternion()
                    )
                    old = targets[joint, "rotation"][frame]
                    q.make_compatible(Quaternion((old[3], *old[:3])))
                    old[:] = (q.x, q.y, q.z, q.w)
