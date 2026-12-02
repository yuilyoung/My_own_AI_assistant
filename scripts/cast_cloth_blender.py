"""Settle the outer clothing shell in Blender while preserving articulated joints and fitted trim."""

from math import exp

import bpy
import numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree


def _mesh_object(name, vertices, polygons):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], polygons)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _smoothstep(value):
    t = max(0, min(1, value))
    return t * t * (3 - 2 * t)


def _freedom(part, point):
    """Pin structural seams, shirt openings and the interfaces between moving limb segments."""
    x, _, z = point
    if part == "Torso":
        neck = _smoothstep((1.235 - z) / 0.11)
        opening = _smoothstep((abs(x) - 0.068) / 0.11)
        hem = _smoothstep((z - 0.17) / 0.11)
        return neck * opening * hem
    lo, hi = (0.785, 1.154) if part.startswith("UpperArm") else (0.477, 0.785)
    return _smoothstep((z - lo) / 0.065) * _smoothstep((hi - z) / 0.068)


def _outer_shell(parts, material):
    vertices, faces, regions, keys = [], [], [], {}
    for obj in parts:
        if material not in obj.data.materials:
            continue
        slot = obj.data.materials.find(material)
        for face in obj.data.polygons:
            if face.material_index != slot:
                continue
            triangle = []
            for index in face.vertices:
                point = obj.matrix_world @ obj.data.vertices[index].co
                # Weld the UV seam for simulation, leaving the exported garment UVs intact.
                key = (obj.name, *[round(coord, 5) for coord in point])
                if key not in keys:
                    keys[key] = len(vertices)
                    vertices.append(point)
                    regions.append(obj.name)
                triangle.append(keys[key])
            if len(set(triangle)) == len(triangle):
                faces.append(triangle)
    if not faces:
        raise ValueError(f"No garment shell found for {material}")
    return vertices, faces, regions


def _settle(vertices, faces, regions, stiff):
    cloth = _mesh_object("Fitting cloth", vertices, faces)
    normals = [vertex.normal.copy() for vertex in cloth.data.vertices]
    # The offset former supports the existing fitted silhouette from beneath.
    former = _mesh_object(
        "Dress form", [v - n * 0.006 for v, n in zip(vertices, normals, strict=True)], faces
    )
    former.modifiers.new("Fabric contact", "COLLISION")
    former.collision.thickness_outer = 0.002
    pinned = cloth.vertex_groups.new(name="Bound seams")
    for index, point in enumerate(vertices):
        weight = 1 - _freedom(regions[index], point)
        if weight > 0:
            pinned.add([index], weight, "REPLACE")
    modifier = cloth.modifiers.new("Drape", "CLOTH")
    settings = modifier.settings
    settings.quality = 4
    settings.mass = 0.18
    settings.vertex_group_mass = pinned.name
    settings.tension_stiffness = 39 if stiff else 24
    settings.compression_stiffness = 32 if stiff else 17
    settings.shear_stiffness = 17 if stiff else 10
    settings.bending_stiffness = 0.34 if stiff else 0.095
    settings.shrink_min = -0.012 if stiff else -0.026
    modifier.collision_settings.distance_min = 0.002
    modifier.point_cache.frame_start = 1
    modifier.point_cache.frame_end = 18
    scene = bpy.context.scene
    old_frame = scene.frame_current
    try:
        for frame in range(1, modifier.point_cache.frame_end + 1):
            scene.frame_set(frame)
        settled = cloth.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        offsets = []
        for i, target in enumerate(settled.vertices):
            displacement = target.co - vertices[i]
            # At the shoulders, facing panels and underarm pivots the outer shell and its
            # articulated lining occupy the same space. Keep their ease within 12 millimetres.
            normal = normals[i]
            tangent = displacement - normal * displacement.dot(normal)
            inward = max(-0.007, min(0.010, displacement.dot(normal)))
            if tangent.length > 0.006:
                tangent = tangent.normalized() * 0.006
            offsets.append((inward * normal + tangent) * _freedom(regions[i], vertices[i]))
        # Relax narrow buckles across the mesh, preserving broad suspended folds.
        # Unsmoothed triangular spring gradients show as dark creases on pale cotton.
        neighbors = [[] for _ in offsets]
        for edge in cloth.data.edges:
            a, b = edge.vertices
            neighbors[a].append(b)
            neighbors[b].append(a)
        for _ in range(4):
            offsets = [
                current.lerp(sum((offsets[j] for j in adjacent), Vector()) / len(adjacent), 0.62)
                if adjacent
                else current
                for current, adjacent in zip(offsets, neighbors, strict=True)
            ]
        return offsets
    finally:
        for obj in (cloth, former):
            mesh = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.meshes.remove(mesh)
        scene.frame_set(old_frame)


def _weave_normals(source, strength):
    # Derive a tangent-space normal field from the actual thread crossings in the
    # tileable photographic swatch. roll() also differentiates across the UV seam.
    width, height = source.size
    samples = np.empty(width * height * 4, np.float32)
    source.pixels.foreach_get(samples)
    rgb = samples.reshape(height, width, 4)[:, :, :3]
    xs = np.linspace(0, width, min(width, 256), endpoint=False, dtype=int)
    ys = np.linspace(0, height, min(height, 256), endpoint=False, dtype=int)
    height_field = rgb[ys[:, None], xs] @ np.array((0.2126, 0.7152, 0.0722))
    dx = np.roll(height_field, 1, axis=1) - np.roll(height_field, -1, axis=1)
    dy = np.roll(height_field, 1, axis=0) - np.roll(height_field, -1, axis=0)
    amplitude = max(0.003, np.percentile(np.hypot(dx, dy), 90))
    field = np.stack(
        (dx * strength / amplitude, dy * strength / amplitude, np.ones_like(dx)), axis=-1
    )
    field[:, :, :2] = np.clip(field[:, :, :2], -0.45, 0.45)
    field /= np.linalg.norm(field, axis=-1, keepdims=True)
    rgba = np.ones((len(ys), len(xs), 4), dtype=np.float32)
    rgba[:, :, :3] = field * 0.5 + 0.5
    result = bpy.data.images.new(source.name + " weave normal", len(xs), len(ys), alpha=False)
    result.colorspace_settings.name = "Non-Color"
    result.pixels.foreach_set(rgba.ravel())
    result.pack()
    return result


def _fabric_surface(character):
    for material_name, roughness, relief in (
        ("outerwear", 0.93 if character == "jihu" else 0.82, 0.20 if character == "jihu" else 0.13),
        ("shirt", 0.86, 0.09),
    ):
        material = bpy.data.materials.get(f"{character}-{material_name}")
        if not material or not material.use_nodes:
            continue
        nodes = material.node_tree.nodes
        shader = next(node for node in nodes if node.type == "BSDF_PRINCIPLED")
        base_color = shader.inputs["Base Color"]
        if not base_color.is_linked:
            continue
        texture = base_color.links[0].from_node
        if texture.type != "TEX_IMAGE":
            continue
        tiled = nodes.new("ShaderNodeTexImage")
        tiled.image = _weave_normals(texture.image, relief)
        normal = nodes.new("ShaderNodeNormalMap")
        material.node_tree.links.new(tiled.outputs["Color"], normal.inputs["Color"])
        material.node_tree.links.new(normal.outputs["Normal"], shader.inputs["Normal"])
        shader.inputs["Roughness"].default_value = roughness


def refine_cloth(character):
    """Apply baked cloth drape to neutral-pose Blender meshes. Keep the original UVs and rig."""
    parts = [
        bpy.data.objects[name]
        for name in ("Torso", "UpperArmL", "UpperArmR", "ForearmL", "ForearmR")
    ]
    vertices, faces, regions = _outer_shell(parts, f"{character}-outerwear")
    offsets = _settle(vertices, faces, regions, character in {"hana", "doyun", "hyeonu"})
    for obj in parts:
        ids = [i for i, name in enumerate(regions) if name == obj.name]
        nearest = KDTree(len(ids))
        for i in ids:
            nearest.insert(vertices[i], i)
        nearest.balance()
        # Move the overlying placket, piping, lapels and buttons together with the cloth.
        # The fitted human body and exposed neck retain their anatomical positions.
        protected = {
            i
            for face in obj.data.polygons
            if any(
                word in obj.data.materials[face.material_index].name.lower()
                for word in ("skin", "neck", "portrait")
            )
            for i in face.vertices
        }
        mesh = obj.data
        original_normals = [vertex.normal.copy() for vertex in mesh.vertices]
        corner_normals = [corner.vector.copy() for corner in mesh.corner_normals]
        local = obj.matrix_world.to_3x3().inverted()
        for vertex in obj.data.vertices:
            if vertex.index in protected:
                continue
            point = obj.matrix_world @ vertex.co
            samples = nearest.find_n(point, 3)
            distance = samples[0][2]
            if distance > 0.065:
                continue
            weights = [1 / max(0.001, d) ** 2 for _, _, d in samples]
            offset = sum(
                (offsets[i] * w for (_, i, _), w in zip(samples, weights, strict=True)), Vector()
            )
            vertex.co += local @ (offset / sum(weights) * exp(-((distance / 0.055) ** 2)))
        mesh.update()
        # glTF-authored split normals would otherwise still light the undraped
        # surface. Rotate them with the new tangent plane to preserve sharp cuffs.
        rotated = {}
        for vertex, previous in zip(mesh.vertices, original_normals, strict=True):
            if (
                vertex.index not in protected
                and previous.length_squared
                and vertex.normal.length_squared
            ):
                rotated[vertex.index] = previous.rotation_difference(vertex.normal)
        mesh.normals_split_custom_set(
            [
                rotated[loop.vertex_index] @ normal if loop.vertex_index in rotated else normal
                for loop, normal in zip(mesh.loops, corner_normals, strict=True)
            ]
        )

    _fabric_surface(character)
