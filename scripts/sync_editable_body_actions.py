"""Transfer the shipped TRS samples onto the same native Blender armature's editable actions.

blender -b -P scripts/sync_editable_body_actions.py -- body.glb actions.glb input.blend output.blend
The model and action library use glTF joint-local axes. Blender edits pose deltas in
native bone-local axes, so each joint's rest orientation must be accounted for.
"""

import argparse
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from author_standing_bow import FPS, Bow, Document  # noqa: E402


def sync(body_path, library, input_path, output):
    model = Document(body_path)
    motion = Document(library)
    rig = Bow(model, {})
    bpy.ops.wm.open_mainfile(filepath=str(input_path.resolve()))
    (arm,) = (obj for obj in bpy.data.objects if obj.type == "ARMATURE")
    scene = bpy.context.scene
    original_action = arm.animation_data.action
    original_time = (scene.frame_current - 1) * scene.render.fps_base / scene.render.fps
    conv = Matrix.Rotation(math.pi / 2, 4, "X")
    bones = arm.data.bones
    native_rest = {b.name: arm.matrix_world @ b.matrix_local for b in bones}
    basis = {
        n: (conv @ rig.neutral[n]).to_quaternion().inverted() @ world.to_quaternion()
        for n, world in native_rest.items()
    }
    for clip in motion.header["animations"]:
        action = bpy.data.actions[clip["name"]]
        arm.animation_data.action = action
        tracks = {}
        for ch in clip["channels"]:
            name = motion.nodes[ch["target"]["node"]]["name"]
            path = ch["target"]["path"]
            samples = motion.array(clip["samplers"][ch["sampler"]]["output"])
            tracks[name, path] = samples
            i = model.ids[name]
            local = rig.rest[i]
            keys = []
            if path == "rotation":
                prop = "rotation_quaternion"
                rest = local.to_quaternion()
                change = basis[name]
                for x, y, z, w in samples:
                    q = change.inverted() @ rest.inverted() @ Quaternion((w, x, y, z)) @ change
                    if keys:
                        q.make_compatible(keys[-1])
                    keys.append(q)
            elif path == "translation":
                prop = "location"
                parent_gl = rig.world_id(model.parents[i])
                at = native_rest[name].to_3x3().inverted() @ (conv @ parent_gl).to_3x3()
                keys = [at @ (Vector(v) - local.translation) for v in samples]
            else:
                raise ValueError(f"Unsupported skeletal track {path}")
            samples_native = np.asarray(keys, np.float32)
            times = np.arange(1, len(keys) + 1, dtype=np.float32)
            dp = arm.pose.bones[name].path_from_id(prop)
            for axis in range(samples_native.shape[1]):
                curve = action.fcurves.find(dp, index=axis)
                if curve is None:
                    raise ValueError(f"Native curve differs: {clip['name']} {name} {prop}")
                if len(curve.keyframe_points) != len(keys):
                    curve.keyframe_points.clear()
                    curve.keyframe_points.add(len(keys))
                    for point in curve.keyframe_points:
                        point.interpolation = "LINEAR"
                curve.keyframe_points.foreach_set(
                    "co", np.column_stack((times, samples_native[:, axis])).ravel()
                )
                curve.update()
        # Evaluate the loaded DCC, including parenting and all seven real actions.
        count = len(next(iter(tracks.values())))
        for frame in (0, count // 4, count // 2, 3 * count // 4, count - 1):
            scene.frame_set(frame + 1)
            rig.local = list(rig.rest)
            for (n, path), vals in tracks.items():
                i = model.ids[n]
                p, q, s = rig.local[i].decompose()
                v = vals[frame]
                if path == "rotation":
                    q = Quaternion((v[3], *v[:3]))
                else:
                    p = Vector(v)
                rig.local[i] = Matrix.LocRotScale(p, q, s)
            for n in ("Hips", "Neck", "HeadBone", "Hand.L", "Hand.R", "Foot.L", "Foot.R"):
                dcc = arm.matrix_world @ arm.pose.bones[n].matrix
                target = conv @ rig.world(n)
                if (dcc.translation - target.translation).length > 0.00015:
                    raise ValueError(f"{clip['name']} sample {frame}: {n} diverged in Blender")
                expected = target.to_quaternion() @ basis[n]
                q = dcc.to_quaternion()
                if 1 - abs(q.dot(expected)) > 1e-5:
                    raise ValueError(f"{clip['name']} sample {frame}: {n} angular mismatch")
    arm.animation_data.action = original_action
    scene.frame_set(round(original_time * FPS) + 1)
    scene.frame_end = max(round(a.frame_range[1]) for a in bpy.data.actions)
    scene.render.fps_base = 1
    scene.render.fps = FPS
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(output.resolve()), compress=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("body", "motion", "original", "output"):
        p.add_argument(name, type=Path)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    sync(a.body, a.motion, a.original, a.output)
