"""Package a Blender body and its 30 Hz skeletal actions as one self-contained GLB."""

import argparse
import hashlib
import json
import os
import struct
import subprocess
import tempfile
from pathlib import Path


def read_glb(path):
    data = path.read_bytes()
    magic, version, length, json_size, chunk = struct.unpack_from("<4sIII4s", data)
    if (magic, version, length, chunk) != (b"glTF", 2, len(data), b"JSON"):
        raise ValueError(f"Invalid glTF header in {path}")
    document = json.loads(data[20 : 20 + json_size])
    size, tag = struct.unpack_from("<I4s", data, 20 + json_size)
    payload = data[28 + json_size :]
    if tag != b"BIN\0" or len(payload) != size or len(document["buffers"]) != 1:
        raise ValueError(f"Expected one embedded binary buffer in {path}")
    return document, payload


BOW_REVISION = 2


def bow_signature(body, binary):
    """Fingerprint the bones, bind matrices and skin surfaces used by the author."""

    def ordered(value):
        return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()

    digest = hashlib.sha256(ordered([body["nodes"], body["skins"]]))
    used = {s["inverseBindMatrices"] for s in body["skins"]}
    for mesh in body["meshes"]:
        digest.update(ordered(mesh.get("name", "")))
        for primitive in mesh["primitives"]:
            used.add(primitive["indices"])
            used.update(
                value
                for key, value in primitive["attributes"].items()
                if key in ("POSITION", "JOINTS_0", "WEIGHTS_0")
            )
    for index in sorted(used):
        accessor = body["accessors"][index]
        view = body["bufferViews"][accessor["bufferView"]]
        digest.update(ordered(accessor))
        offset = view.get("byteOffset", 0)
        digest.update(binary[offset : offset + view["byteLength"]])
    return digest.hexdigest()


def bow_revision(actions):
    clip = next((clip for clip in actions.get("animations", []) if clip["name"] == "bow"), {})
    return clip.get("extras", {}).get("companionStandingBow", {})


def pack(body_path, actions_path, output_path, height):
    body, geometry = read_glb(body_path)
    # Rebuild the production bow against the edited body, including when a
    # creator starts with the original downloadable animation library.
    actors = {
        node.get("extras", {}).get("cast_id")
        for node in body["nodes"]
        if node.get("extras", {}).get("cast_id")
        in {"hana", "isol", "seorin", "doyun", "jihu", "hyeonu"}
    }
    if len(actors) > 1:
        raise ValueError("Expected an individual cast member")
    actions, keyframes = read_glb(actions_path)
    signature = bow_signature(body, geometry) if actors else None
    mark = bow_revision(actions)
    if actors and (mark.get("version") != BOW_REVISION or mark.get("body") != signature):
        with tempfile.TemporaryDirectory() as temp:
            revised = Path(temp) / "actions.glb"
            subprocess.run(
                [
                    os.environ.get("BLENDER_BIN", "blender"),
                    "-b",
                    "-t",
                    "1",
                    "--python-exit-code",
                    "1",
                    "-P",
                    str(Path(__file__).with_name("author_standing_bow.py")),
                    "--",
                    str(body_path),
                    str(revised),
                    "--actor",
                    actors.pop(),
                    "--library",
                    str(actions_path),
                ],
                check=True,
            )
            actions, keyframes = read_glb(revised)
    if body.get("animations") or not 1.3 < height < 2.2:
        raise ValueError("Expected a standing actor in metres and an unanimated rig")

    joints = {}
    for skin in body["skins"]:
        for index in skin["joints"]:
            name = body["nodes"][index]["name"]
            if joints.setdefault(name, index) != index:
                raise ValueError(f"Ambiguous skeletal joint {name}")
    view_offset = len(body["bufferViews"])
    accessor_offset = len(body["accessors"])
    for view in actions["bufferViews"]:
        if view["buffer"] != 0:
            raise ValueError("Actions must use an embedded buffer")
        body["bufferViews"].append(
            {**view, "byteOffset": len(geometry) + view.get("byteOffset", 0)}
        )
    for accessor in actions["accessors"]:
        if "sparse" in accessor:
            raise ValueError("Expected dense, regularly sampled skeletal actions")
        body["accessors"].append({**accessor, "bufferView": view_offset + accessor["bufferView"]})

    clips = actions["animations"]
    required = {"idle", "wave", "bow", "nod", "point", "tilt", "speak"}
    if {clip["name"] for clip in clips} != required or len(clips) != len(required):
        raise ValueError(f"Expected one clip per action: {sorted(required)}")
    for clip in clips:
        for channel in clip["channels"]:
            target = channel["target"]
            if target["path"] not in ("rotation", "translation"):
                raise ValueError("Facial expressions must remain available to the speech player")
            name = actions["nodes"][target["node"]]["name"]
            target["node"] = joints[name]
        for sampler in clip["samplers"]:
            sampler["input"] += accessor_offset
            sampler["output"] += accessor_offset
    body["animations"] = clips
    scene = body["scenes"][body.get("scene", 0)]
    scene.setdefault("extras", {})["companionHeight"] = height
    binary = geometry + keyframes
    body["buffers"][0]["byteLength"] = len(binary)
    encoded = json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode()
    encoded += b" " * (-len(encoded) % 4)
    header = struct.pack(
        "<4sIII4s", b"glTF", 2, 28 + len(encoded) + len(binary), len(encoded), b"JSON"
    )
    output_path.write_bytes(header + encoded + struct.pack("<I4s", len(binary), b"BIN\0") + binary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("body", type=Path)
    parser.add_argument("actions", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--height", type=float, required=True, help="Standing crown-to-sole height in metres"
    )
    args = parser.parse_args()
    pack(args.body, args.actions, args.output, args.height)
