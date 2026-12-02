"""Model the six runtime GLBs in Blender, retaining their articulated facial shapes.

Called by create_cast_models.py. Coordinates inside Blender are Z-up; the final
glTF export converts back to the Y-up coordinates used by the web renderer.
"""

import argparse
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix

sys.path.insert(0, str(Path(__file__).resolve().parent))


def model_face():
    """Smooth and subdivide the measured cranium in all seven facial poses."""
    head = bpy.data.objects["FaceSurface"]
    keys = head.data.shape_keys.key_blocks
    names = [key.name for key in keys if key != keys[0]]
    code = head.vertex_groups.new(name="Relax cheeks and scalp")
    landmarks = [bpy.data.objects[n].location for n in ("LidL", "LidR", "Mouth")]
    for vertex in head.data.vertices:
        # Protect the mobile rim of each eyelid and the vermilion border. The
        # jaw, cheek and temple can relax into a continuous rounded surface.
        x, _, z = vertex.co
        weight = min(
            1 - np.exp(-(((x - p.x) / 0.058) ** 2 + ((z - p.z) / 0.024) ** 2)) for p in landmarks
        )
        code.add([vertex.index], float(weight), "REPLACE")
    relax = head.modifiers.new("Relax the jaw and cheeks", "SMOOTH")
    relax.factor = 0.22
    relax.iterations = 2
    relax.vertex_group = code.name
    surface = head.modifiers.new("Continuous facial planes", "SUBSURF")
    surface.subdivision_type = "CATMULL_CLARK"
    surface.levels = 1
    surface.uv_smooth = "PRESERVE_BOUNDARIES"
    # Keep the photographed lids and mouth in register with their inset parts.
    editable = bmesh.new()
    editable.from_mesh(head.data)
    crease = editable.edges.layers.float.get("crease_edge") or editable.edges.layers.float.new(
        "crease_edge"
    )
    for edge in editable.edges:
        if edge.is_boundary:
            edge[crease] = 0.92
    editable.to_mesh(head.data)
    editable.free()

    graph = bpy.context.evaluated_depsgraph_get()
    bpy.context.view_layer.update()
    basis = bpy.data.meshes.new_from_object(
        head.evaluated_get(graph), preserve_all_data_layers=True, depsgraph=graph
    )
    coordinates = {}
    for name in names:
        keys[name].value = 1
        bpy.context.view_layer.update()
        evaluated_head = head.evaluated_get(graph)
        evaluated_mesh = evaluated_head.to_mesh()
        if len(evaluated_mesh.vertices) != len(basis.vertices):
            raise ValueError(f"Facial expression changed topology: {name}")
        co = np.empty(len(basis.vertices) * 3, dtype=np.float32)
        evaluated_mesh.vertices.foreach_get("co", co)
        coordinates[name] = co
        evaluated_head.to_mesh_clear()
        keys[name].value = 0
    original = head.data
    head.modifiers.clear()
    head.data = basis
    head.vertex_groups.clear()
    basis.name = "Fitted portrait with sculpted jaw and cheeks"
    head.shape_key_add(name="Basis")
    for name, co in coordinates.items():
        key = head.shape_key_add(name=name)
        key.data.foreach_set("co", co)
    bpy.data.meshes.remove(original)
    for poly in head.data.polygons:
        poly.use_smooth = True


def model_eyes():
    """Fit rounded scleral volumes behind the textured gaze inserts and eyelids."""
    white = bpy.data.materials.new("Sclera")
    white.diffuse_color = (0.70, 0.64, 0.60, 1)
    white.use_nodes = True
    shader = white.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = white.diffuse_color
    shader.inputs["Roughness"].default_value = 0.35
    for side in ("L", "R"):
        lid = bpy.data.objects["Lid" + side]
        width = max(v.co.x for v in lid.data.vertices) - min(v.co.x for v in lid.data.vertices)
        radius = width * 0.44
        editable = bmesh.new()
        bmesh.ops.create_uvsphere(editable, u_segments=28, v_segments=16, radius=radius)
        # The corneal front stays behind the textured surface at every gaze
        # angle. Its enclosed rear remains visible through the lateral canthi.
        for v in editable.verts:
            v.co.y = v.co.y * 0.83 + radius * 0.85
            v.co.z *= 0.82
        mesh = bpy.data.meshes.new("Eye globe")
        editable.to_mesh(mesh)
        editable.free()
        mesh.materials.append(white)
        for poly in mesh.polygons:
            poly.use_smooth = True
        globe = bpy.data.objects.new("Sclera" + side, mesh)
        bpy.context.collection.objects.link(globe)
        globe.parent = lid


def export_cast(destination):
    # The tailored neckline can create concave N-gons. Resolve those polygons
    # before export so Blender can generate MikkTSpace tangents for the fabric.
    torso = bpy.data.objects["Torso"]
    if any(len(face.vertices) > 4 for face in torso.data.polygons):
        triangulate = torso.modifiers.new("Triangulate the tailored collar", "TRIANGULATE")
        triangulate.min_vertices = 5
        triangulate.ngon_method = "CLIP"
        bpy.context.view_layer.objects.active = torso
        bpy.ops.object.modifier_apply(modifier=triangulate.name)
        # A cut exactly along a knit seam can leave three collinear corners.
        # The zero-area sliver has no defined tangent basis.
        cloth = bmesh.new()
        cloth.from_mesh(torso.data)
        slivers = [face for face in cloth.faces if face.calc_area() < 1e-9]
        if slivers:
            bmesh.ops.delete(cloth, geom=slivers, context="FACES")
            cloth.to_mesh(torso.data)
            torso.data.update()
        cloth.free()
    # glTF skins carry their bind transforms. Bake rest coordinates into the
    # mesh and leave each skinned renderable at the scene root so its parent
    # transform cannot be applied twice by another viewer.
    bpy.context.view_layer.update()
    for obj in bpy.context.scene.objects:
        if obj.type == "MESH" and any(mod.type == "ARMATURE" for mod in obj.modifiers):
            world = obj.matrix_world.copy()
            obj.parent = None
            obj.data.transform(world)
            obj.matrix_world = Matrix.Identity(4)
    bpy.context.view_layer.update()
    bpy.ops.export_scene.gltf(
        filepath=str(destination),
        export_format="GLB",
        export_yup=True,
        export_animations=False,
        export_morph=True,
        export_morph_normal=True,
        export_tangents=True,
        export_try_sparse_sk=True,
        export_extras=True,
    )


def main():
    from blender_cast_body import refine_body
    from blender_cast_hair import refine_hair
    from cast_cloth_blender import refine_cloth

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("characters", nargs="+")
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    options.output.mkdir(parents=True, exist_ok=True)
    for actor in options.characters:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(options.input / f"{actor}.glb"))
        model_face()
        model_eyes()
        refine_body(actor)
        refine_cloth(actor)
        refine_hair(actor)
        export_cast(options.output / f"{actor}.glb")


if __name__ == "__main__":
    main()
