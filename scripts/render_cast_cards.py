"""Photograph the six runtime GLBs in Blender 4.3+ for the 5:4 cast cards.

blender -b -P scripts/render_cast_cards.py
blender -b -P scripts/render_cast_cards.py -- --output /tmp/portraits isol
"""

import argparse
import sys
from dataclasses import dataclass
from math import radians
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

WEB = Path(__file__).resolve().parents[1] / "apps/web/src"
MODELS = WEB / "models3d"
SCENES = WEB / "scenes3d"


@dataclass(frozen=True)
class Pose:
    shoulder_turn: float
    head_turn: float
    head_tilt: float
    chin: float
    headroom: float
    offset: float
    lens: float
    smile: float


# Shoulders turn away while the face settles back towards the lens.
POSES = {
    "hana": Pose(14, -5, -8, 2, 0.038, -0.042, 96, 0.48),
    "isol": Pose(-20, 11, 4.5, -1, 0.052, 0.032, 90, 0.82),
    "seorin": Pose(18, -9, -3.5, 1, 0.047, -0.030, 93, 0.48),
    "doyun": Pose(-16, 9, -4, 2.2, 0.035, 0.037, 96, 0.38),
    "jihu": Pose(13, -4, 6.5, 0.8, 0.045, -0.029, 92, 0.67),
    "hyeonu": Pose(-20, 11, 7.5, 2.5, 0.045, 0.034, 97, 0.40),
}


def point_at(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def area_light(name, position, power, diameter, color):
    light = bpy.data.lights.new(name, "AREA")
    light.energy = power
    light.shape = "DISK"
    light.size = diameter
    light.color = color
    obj = bpy.data.objects.new(name, light)
    bpy.context.collection.objects.link(obj)
    obj.location = position
    point_at(obj, (0, 0, 1.54))


def composite_background(scene, path):
    scene.render.film_transparent = True
    scene.use_nodes = True
    nodes = scene.node_tree.nodes
    links = scene.node_tree.links
    nodes.clear()
    plate = nodes.new("CompositorNodeImage")
    plate.image = bpy.data.images.load(str(path))
    crop = nodes.new("CompositorNodeScale")
    crop.space = "RENDER_SIZE"
    crop.frame_method = "CROP"
    links.new(plate.outputs["Image"], crop.inputs["Image"])
    subject = nodes.new("CompositorNodeRLayers")
    over = nodes.new("CompositorNodeAlphaOver")
    links.new(crop.outputs["Image"], over.inputs[1])
    links.new(subject.outputs["Image"], over.inputs[2])
    output = nodes.new("CompositorNodeComposite")
    links.new(over.outputs["Image"], output.inputs["Image"])


def pose_for_portrait(pose, name):
    # Offset a relaxed arm and let the neck take the first part of the turn.
    # The head can then address the lens without twisting the entire torso.
    shoulder_pitch = 4.0 if name in ("hana", "hyeonu") else 1.7
    torso = bpy.data.objects["Torso"]
    torso.rotation_mode = "XYZ"
    torso.rotation_euler = tuple(
        radians(a) for a in (shoulder_pitch, -0.28 * pose.head_tilt, pose.shoulder_turn)
    )
    neck = bpy.data.objects["Neck"]
    neck.rotation_mode = "XYZ"
    neck.rotation_euler = tuple(
        radians(a) for a in (0.25 * pose.chin, 0.22 * pose.head_tilt, 0.30 * pose.head_turn)
    )
    head = bpy.data.objects["Head"]
    head.rotation_mode = "XYZ"
    head.rotation_euler = tuple(
        radians(a)
        for a in (
            0.75 * pose.chin - shoulder_pitch * 0.7,
            0.78 * pose.head_tilt,
            0.70 * pose.head_turn,
        )
    )
    near_side = "L" if pose.shoulder_turn < 0 else "R"
    sign = 1 if near_side == "L" else -1
    near = bpy.data.objects["UpperArm" + near_side]
    near.rotation_mode = "XYZ"
    near.rotation_euler = (radians(-8), radians(sign * 4), radians(sign * 4))
    elbow = bpy.data.objects["Forearm" + near_side]
    elbow.rotation_mode = "XYZ"
    elbow.rotation_euler.x = radians(-14)
    expressions = bpy.data.objects["FaceSurface"].data.shape_keys.key_blocks
    expressions["smile"].value = pose.smile
    expressions["browRaiseL"].value = 0.14 if name in ("hana", "hyeonu") else 0.05
    expressions["browRaiseR"].value = 0.08
    return head


def gaze_at_camera(camera):
    for side in ("L", "R"):
        pupil = bpy.data.objects["Eye" + side]
        towards_lens = (pupil.matrix_world.inverted() @ camera.location).normalized()
        pupil.location.x += max(-0.0035, min(0.0035, towards_lens.x * 0.018))
        pupil.location.z += max(-0.0014, min(0.0014, towards_lens.z * 0.013))


def portrait(name, output_dir, samples, scale):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 4
    scene.render.resolution_x = 640
    scene.render.resolution_y = 512
    scene.render.resolution_percentage = scale
    # Match the live WebGL stage and retain detail in light fabric.
    scene.view_settings.view_transform = "Khronos PBR Neutral"
    scene.world = bpy.data.worlds.new("Ambient daylight")
    scene.world.use_nodes = True
    ambient = scene.world.node_tree.nodes["Background"]
    ambient.inputs[0].default_value = (0.91, 0.95, 1, 1)
    ambient.inputs[1].default_value = 0.56
    composite_background(scene, SCENES / f"{name}.webp")

    bpy.ops.import_scene.gltf(filepath=str(MODELS / f"{name}.glb"))
    pose = POSES[name]
    skeleton = next((obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE"), None)
    full_body = skeleton is not None and "Hips" in skeleton.pose.bones
    if full_body:
        # The body GLB includes separately baked actions. Take a still from its resting pose.
        if skeleton.animation_data:
            idle = next(
                (track for track in skeleton.animation_data.nla_tracks if track.name == "idle"),
                None,
            )
            if idle and len(idle.strips):
                skeleton.animation_data.action = idle.strips[0].action
            for track in skeleton.animation_data.nla_tracks:
                track.mute = True
        scene.frame_set(1)
        for part in scene.objects:
            if part.type == "MESH" and part.data.shape_keys:
                for side in ("L", "R"):
                    shape = part.data.shape_keys.key_blocks.get("mouthSmile_" + side)
                    if shape:
                        shape.value = pose.smile * 0.52
        subject = [obj for obj in scene.objects if obj.type == "MESH"]
    else:
        head = pose_for_portrait(pose, name)
        subject = [head, *head.children_recursive]

    # A broad window gives soft shadow transitions across cheeks and clothing.
    area_light("Window", (-1.6, -2.2, 3.1), 90, 2.5, (1.0, 0.95, 0.88))
    area_light("Bounce", (1.7, -2.2, 1.9), 48, 2.8, (0.91, 0.96, 1.0))
    area_light("Hair light", (1.0, 1.1, 3.1), 100, 1.75, (1.0, 0.92, 0.83))
    bpy.ops.object.camera_add(location=(pose.offset * 2.0, -3.12, 1.66))
    camera = bpy.context.object
    if full_body:
        camera.location = (pose.shoulder_turn * 0.018, -2.05, 1.59)
    camera.data.type = "PERSP"
    camera.data.lens = pose.lens
    camera.data.sensor_width = 36
    scene.camera = camera
    # Register the crown against the top of the frame, including the different
    # fitted head sizes and the full extent of each hairstyle.
    bpy.context.view_layer.update()
    vertices = (
        part.matrix_world @ vertex.co
        for part in subject
        if part.type == "MESH"
        for vertex in part.data.vertices
    )
    crown = max(vertices, key=lambda vertex: vertex.z)
    target_height = crown.z - 0.42
    for _ in range(3):
        point_at(camera, (pose.offset, 0, target_height))
        bpy.context.view_layer.update()
        image_y = world_to_camera_view(scene, camera, crown).y
        frame_height = (camera.location - crown).length * 36 / camera.data.lens * 0.8
        target_height += (image_y - (1 - pose.headroom)) * frame_height
    if not full_body:
        gaze_at_camera(camera)
    scene.render.image_settings.file_format = "WEBP"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.quality = 92
    scene.render.filepath = str(output_dir / f"{name}.webp")
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", nargs="*", help="Cast IDs, defaults to all six.")
    parser.add_argument("--output", type=Path, default=MODELS)
    parser.add_argument("--samples", type=int, default=144)
    parser.add_argument("--scale", type=int, default=100)
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else [])
    names = options.names or list(POSES)
    unknown = set(names).difference(POSES)
    if unknown:
        parser.error(f"Unknown cast IDs: {', '.join(sorted(unknown))}")
    options.output.mkdir(parents=True, exist_ok=True)
    for name in names:
        portrait(name, options.output.resolve(), options.samples, options.scale)
