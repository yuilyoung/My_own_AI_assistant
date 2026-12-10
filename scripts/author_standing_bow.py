"""Bake an original, planted standing bow on the actual glTF skeleton with Blender 4.3+.

Example: blender -b -P scripts/author_standing_bow.py -- body.glb revised.glb
Use --library path/to/actions.glb to update an editable detached glTF action library
instead: the first input still supplies the actual actor's body and joint bases.
The original geometry and clip timings are preserved. The bow uses the hips and spine;
across clips the forearm is corrected only where relaxed hands approach clothing.
A revision/fitting fingerprint permits byte-identical packing of already fitted actions.
"""

import argparse
import json
import math
import struct
import sys
from pathlib import Path

import numpy as np
from mathutils import Matrix, Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pack_fullbody_actor import BOW_REVISION, bow_revision, bow_signature  # noqa: E402
from relaxed_hand_clearance import apply_relaxed_clearance  # noqa: E402

# Original everyday bow amplitude in degrees, before a small follow-through of the spine.
HINGE = {"hana": 24.5, "isol": 26.0, "seorin": 25.5, "doyun": 24.0, "jihu": 26.5, "hyeonu": 25.5}
FPS = 60
BOW_SAMPLES = 133  # 2.2 seconds, including both endpoints
X = Vector((1, 0, 0))  # glTF +Y up, +Z forward


class Document:
    def __init__(self, path):
        self.bytes = bytearray(path.read_bytes())
        magic, version, length, json_len, tag = struct.unpack_from("<4sIII4s", self.bytes)
        if (magic, version, length, tag) != (b"glTF", 2, len(self.bytes), b"JSON"):
            raise ValueError(f"Invalid GLB: {path}")
        self.header = json.loads(self.bytes[20 : 20 + json_len])
        self.offset = 28 + json_len
        self.nodes = self.header["nodes"]
        self.parents = {c: i for i, n in enumerate(self.nodes) for c in n.get("children", [])}
        self.ids = {n["name"]: i for i, n in enumerate(self.nodes) if "name" in n}

    def array(self, index):
        a = self.header["accessors"][index]
        v = self.header["bufferViews"][a["bufferView"]]
        dim = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[a["type"]]
        if a["componentType"] != 5126 or v.get("byteStride", dim * 4) != dim * 4:
            raise ValueError("Expected dense, float32 body animation samples")
        return np.ndarray(
            (a["count"], dim),
            "<f4",
            self.bytes,
            offset=self.offset + v.get("byteOffset", 0) + a.get("byteOffset", 0),
        )

    def sample_actions_at_60hz(self):
        """Upgrade editable 30 Hz libraries while retaining the fitted joint path and duration."""
        replacements = {}
        for clip in self.header["animations"]:
            for sampler in clip["samplers"]:
                times = self.array(sampler["input"]).ravel()
                if np.allclose(times, np.arange(len(times)) / FPS, atol=1e-6):
                    continue
                if not np.allclose(times, np.arange(len(times)) / 30, atol=1e-6):
                    raise ValueError(f"Unsupported action timing in {clip['name']}")
                replacements[sampler["input"]] = np.arange(2 * len(times) - 1) / FPS
                index = sampler["output"]
                if index in replacements:
                    continue
                values = self.array(index).astype(np.float64)
                is_rotation = values.shape[1] == 4
                if is_rotation:
                    # Equivalent antipodal quaternions must not send an in-between
                    # through a half turn. Unwrap the whole sequence before fitting.
                    flips = np.sum(values[:-1] * values[1:], axis=1) < 0
                    values[1:] *= np.cumprod(np.where(flips, -1, 1))[:, None]
                delta = np.diff(values, axis=0)
                slopes = np.zeros_like(values)
                a, b = delta[:-1], delta[1:]
                np.divide(2 * a * b, a + b, out=slopes[1:-1], where=a * b > 0)
                mid = (values[:-1] + values[1:]) / 2 + (slopes[:-1] - slopes[1:]) / 8
                if is_rotation:
                    mid /= np.linalg.norm(mid, axis=1, keepdims=True)
                expanded = np.empty((2 * len(times) - 1, values.shape[1]), dtype="<f4")
                expanded[::2], expanded[1::2] = values, mid
                replacements[index] = expanded

        if not replacements:
            return
        views = self.header["bufferViews"]
        payload = memoryview(self.bytes)[self.offset :]
        changed = {}
        for index, values in replacements.items():
            accessor = self.header["accessors"][index]
            view_id = accessor["bufferView"]
            if accessor.get("byteOffset", 0) or view_id in changed:
                raise ValueError("Expected one dense action track per buffer view")
            changed[view_id] = np.asarray(values, dtype="<f4").tobytes()
            accessor["count"] = len(values)
        # Preserve unrelated data, including overlapping geometry views. Keep
        # original accessors and put all upgraded channels in a compact tail.
        first = min(views[v].get("byteOffset", 0) for v in changed)
        if any(
            v.get("byteOffset", 0) + v["byteLength"] > first
            for i, v in enumerate(views)
            if i not in changed
        ):
            first = len(payload)
        binary = bytearray(payload[:first])
        for view_id, block in sorted(changed.items()):
            binary.extend(b"\0" * (-len(binary) % 4))
            views[view_id].update(byteOffset=len(binary), byteLength=len(block))
            binary.extend(block)
        self.header["buffers"][0]["byteLength"] = len(binary)
        self.bytes = binary
        self.offset = 0

    def bow(self):
        (clip,) = (c for c in self.header["animations"] if c["name"] == "bow")
        outputs = {}
        data = set()
        for ch in clip["channels"]:
            joint = self.nodes[ch["target"]["node"]]["name"]
            path = ch["target"]["path"]
            s = clip["samplers"][ch["sampler"]]
            if s.get("interpolation", "LINEAR") != "LINEAR" or path not in (
                "rotation",
                "translation",
            ):
                raise ValueError("Expected a linear, skeleton-only bow")
            if not np.allclose(
                self.array(s["input"]).ravel(), np.arange(BOW_SAMPLES) / FPS, atol=1e-6
            ):
                raise ValueError("Expected the 2.2 s, 133-sample bow")
            if s["output"] in data:
                raise ValueError("Shared bow output")
            data.add(s["output"])
            outputs[joint, path] = self.array(s["output"])
        if any(
            s["output"] in data
            for c in self.header["animations"]
            if c is not clip
            for s in c["samplers"]
        ):
            raise ValueError("A different clip shares bow samples")
        return outputs


def transform(node):
    if "matrix" in node:
        return Matrix(np.asarray(node["matrix"]).reshape(4, 4).T)
    q = node.get("rotation", (0, 0, 0, 1))
    return Matrix.LocRotScale(
        Vector(node.get("translation", (0, 0, 0))),
        Quaternion((q[3], *q[:3])),
        Vector(node.get("scale", (1, 1, 1))),
    )


def ease(t, t0, t1):
    x = min(1, max(0, (t - t0) / (t1 - t0)))
    return x * x * x * (10 + x * (-15 + 6 * x))


def bend_curve(t, start, low, leave, rest):
    return ease(t, start, low) * (1 - ease(t, leave, rest))


class Bow:
    def __init__(self, rig, channels):
        self.ids = rig.ids
        self.parents = rig.parents
        self.rest = [transform(n) for n in rig.nodes]
        for (name, path), values in channels.items():
            i = self.ids[name]
            pos, rot, scale = self.rest[i].decompose()
            v = values[0]
            if path == "translation":
                pos = Vector(v)
            else:
                rot = Quaternion((v[3], *v[:3]))
            self.rest[i] = Matrix.LocRotScale(pos, rot, scale)
        self.local = list(self.rest)
        self.neutral = {n: self.world(n) for n in self.ids}

    def world_id(self, i):
        if i not in self.parents:
            return self.local[i].copy()
        return self.world_id(self.parents[i]) @ self.local[i]

    def world(self, name):
        return self.world_id(self.ids[name])

    def rotation(self, name, world_rotation):
        i = self.ids[name]
        parent_rot = self.world_id(self.parents[i]).to_quaternion()
        pos, _, scale = self.local[i].decompose()
        self.local[i] = Matrix.LocRotScale(pos, parent_rot.inverted() @ world_rotation, scale)

    def pitch(self, name, angle):
        self.rotation(name, Quaternion(X, math.radians(angle)) @ self.world(name).to_quaternion())

    def aim(self, joint, child, target):
        origin = self.world(joint).translation
        delta = (self.world(child).translation - origin).rotation_difference(target - origin)
        self.rotation(joint, delta @ self.world(joint).to_quaternion())

    def solve_limb(self, root, middle, end, target):
        a, b, c = (self.neutral[n].translation for n in (root, middle, end))
        # Use the original signed elbow/knee plane; switching pole sides would pop a limb.
        baseline = (c - a).normalized()
        pole = (b - a) - baseline * (b - a).dot(baseline)
        origin = self.world(root).translation
        ray = target - origin
        axis = ray.normalized()
        upper, lower = (b - a).length, (c - b).length
        length = min(upper + lower - 1e-6, max(abs(upper - lower) + 1e-6, ray.length))
        along = (length**2 + upper**2 - lower**2) / (2 * length)
        perp = (pole - axis * axis.dot(pole)).normalized()
        elbow = origin + axis * along + perp * math.sqrt(max(0, upper**2 - along**2))
        self.aim(root, middle, elbow)
        self.aim(middle, end, origin + axis * length)

    def sample(self, t, hinge):
        self.local = list(self.rest)
        hip = bend_curve(t, 0.10, 0.96, 1.21, 2.10)
        spine = bend_curve(t, 0.15, 1.00, 1.22, 2.12)
        chest = bend_curve(t, 0.18, 1.02, 1.24, 2.14)
        # The trunk starts returning first. The head stays directed slightly
        # lower as the hips rise, then the neck settles before the last sample.
        lag = 0.115 * ease(t, 1.05, 1.22) * (1 - ease(t, 2.06, 2.20))
        head_time = t - lag
        follow = (
            hinge * (bend_curve(head_time, 0.10, 0.96, 1.21, 2.10) - hip)
            + 4.1 * (bend_curve(head_time, 0.15, 1.00, 1.22, 2.12) - spine)
            + 2.4 * (bend_curve(head_time, 0.18, 1.02, 1.24, 2.14) - chest)
        )
        recognition = bend_curve(head_time, 0.01, 0.25, 1.19, 2.11)
        look = bend_curve(head_time, 0.14, 0.89, 1.19, 2.11)
        clearance = bend_curve(t, 0.0, 0.24, 1.97, 2.20)
        shift = bend_curve(t, 0.08, 0.95, 1.22, 2.09)
        h = self.neutral["Neck"].translation.y / 1.42
        # Restrained backward weight transfer over the planted mid-foot.
        offset = Vector((0, -0.012 * h * shift, -0.041 * h * shift))
        i = self.ids["Hips"]
        parent = self.world_id(self.parents[i])
        hip_local = self.local[i].copy()
        hip_local.translation += parent.to_3x3().inverted() @ offset
        self.local[i] = hip_local
        self.pitch("Hips", hinge * hip)
        self.pitch("Spine", 4.1 * spine)
        self.pitch("Chest", 2.4 * chest)
        self.pitch("Neck", 0.8 * recognition + 1.9 * look + 0.4 * follow)
        self.pitch("HeadBone", 1.6 * recognition + 3.6 * look + 0.6 * follow)
        for side in ("L", "R"):
            s = "." + side
            foot = "Foot" + s
            wrist = "Hand" + s
            shoulder = "UpperArm" + s
            self.solve_limb("Thigh" + s, "Shin" + s, foot, self.neutral[foot].translation)
            self.rotation(foot, self.neutral[foot].to_quaternion())
            shoulder_delta = self.world(shoulder).translation - self.neutral[shoulder].translation
            # Let both arms hang under gravity as the shoulders advance. Their hands
            # skim ahead of the thighs, below the standing wrists, without gripping.
            target = self.neutral[wrist].translation + Vector(
                (0, shoulder_delta.y * 0.89, shoulder_delta.z * 0.51)
            )
            # Move away from the side seams before the fabric/hand silhouettes
            # overlap. Release into the original idle wrist without a cut.
            sign = 1 if self.neutral[wrist].translation.x > 0 else -1
            target.x += sign * h * clearance * (0.021 + 0.023 * (1 - hip))
            target.z += h * clearance * 0.021 * (1 - hip)
            target.y -= 0.012 * h * chest
            self.solve_limb(shoulder, "Forearm" + s, wrist, target)
            self.rotation(
                wrist, Quaternion(X, math.radians(7 * chest)) @ self.neutral[wrist].to_quaternion()
            )


def author(source, output, actor, library=None):
    body = Document(source)
    dest = Document(library) if library else body
    signature = bow_signature(body.header, memoryview(body.bytes)[body.offset :])
    old = bow_revision(dest.header)
    if old.get("version") == BOW_REVISION and old.get("body") == signature:
        output.write_bytes(dest.bytes)
        return
    dest.sample_actions_at_60hz()
    tracks = dest.bow()
    # Start a refit from the original resting forearm, even if this library
    # was previously adjusted against the trousers of a different body.
    neutral = old.get("forearms", {})
    for side in ("L", "R"):
        name = "Forearm." + side
        values = tracks[name, "rotation"]
        if name in neutral:
            values[0], values[-1] = neutral[name]
        else:
            neutral[name] = [values[0].tolist(), values[-1].tolist()]
    model = Bow(body, tracks)
    previous = {}
    # The final clearance pass uses the same contact rule on adjacent clips.
    for (n, kind), values in tracks.items():
        if kind == "rotation":
            previous[n] = Quaternion((values[0, 3], *values[0, :3]))
    for frame in range(1, BOW_SAMPLES - 1):
        model.sample(frame / FPS, HINGE[actor])
        for (n, kind), values in tracks.items():
            mat = model.local[model.ids[n]]
            if kind == "translation":
                values[frame] = mat.translation
            else:
                q = mat.to_quaternion()
                q.make_compatible(previous[n])
                previous[n] = q
                values[frame] = (q.x, q.y, q.z, q.w)
    apply_relaxed_clearance(body, dest, actor)
    bow = next(c for c in dest.header["animations"] if c["name"] == "bow")
    bow.setdefault("extras", {})["companionStandingBow"] = {
        "version": BOW_REVISION,
        "body": signature,
        "forearms": neutral,
    }
    doc = json.dumps(dest.header, separators=(",", ":"), ensure_ascii=False).encode()
    doc += b" " * (-len(doc) % 4)
    binary = memoryview(dest.bytes)[dest.offset :]
    with output.open("wb") as stream:
        stream.write(
            struct.pack("<4sIII4s", b"glTF", 2, 28 + len(doc) + len(binary), len(doc), b"JSON")
        )
        stream.write(doc)
        stream.write(struct.pack("<I4s", len(binary), b"BIN\0"))
        stream.write(binary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--actor", choices=HINGE)
    parser.add_argument("--library", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    name = args.actor or args.source.stem.split("-")[0]
    author(args.source, args.output, name, args.library)
