"""Measure marked face texture and registered joints in painted.py's Chromium capture."""

import argparse
import json
import math
from pathlib import Path

import cv2
import numpy as np

# In the original art, the face starts in a known stage transform. Hair texture
# by the crown, the screen-left eye and the chin are visible in the front view.
FACES = {
    "hana": ((57, 5, 0.24046875), (181, 13), (428, 297), (515, 478)),
    "isol": ((42, 4, 0.46 / 1.81), (181, 13), (469, 312), (552, 516)),
    "seorin": ((62, 6, 354 / 1536), (186, 16), (472, 218), (537, 352)),
}


def face_tracks(folder, actor):
    (ox, oy, scale), crown, eye, chin = FACES[actor]
    marks = np.array(
        [
            crown,
            (ox + eye[0] * scale, oy + eye[1] * scale),
            (ox + chin[0] * scale, oy + chin[1] * scale),
        ],
        dtype=np.float32,
    )
    times = [*range(0, 64, 4), 63]
    previous = cv2.imread(str(folder / "bow-000.png"), 0)
    screen_scale = previous.shape[1] / 360
    offsets = np.array(
        [(x, y) for x in (-3, 0, 3) for y in (-3, 0, 3)], dtype=np.float32
    )
    initial = ((marks[:, None, :] + offsets[None, :, :]) * screen_scale).reshape(
        -1, 1, 2
    )
    points = initial.copy()
    valid = np.ones(len(points), dtype=bool)
    for frame in times[1:]:
        current = cv2.imread(str(folder / f"bow-{frame:03}.png"), 0)
        moved, ok, _ = cv2.calcOpticalFlowPyrLK(
            previous, current, points, None, winSize=(21, 21), maxLevel=3
        )
        back, back_ok, _ = cv2.calcOpticalFlowPyrLK(
            current, previous, moved, None, winSize=(21, 21), maxLevel=3
        )
        valid &= (
            (ok.ravel() == 1)
            & (back_ok.ravel() == 1)
            & (np.linalg.norm(points - back, axis=2).ravel() <= 0.7 * screen_scale)
        )
        previous, points = current, moved
    displacements = ((points - initial) / screen_scale).reshape(3, -1, 2)
    result = {}
    for name, region, accepted in zip(
        ("crown", "eye", "chin"), displacements, valid.reshape(3, -1), strict=True
    ):
        samples = region[accepted]
        if len(samples) < 3:
            raise ValueError(f"{folder}/{name}: only {len(samples)} reliable samples")
        result[name] = {
            "accepted": len(samples),
            "delta_xy": np.median(samples, axis=0).astype(float).round(2).tolist(),
        }
    return result


def summarize(folder, actor):
    poses = json.loads((folder / "measurements.json").read_text())
    bow = poses["bow"][0]
    rest, near_bottom = bow[0], bow[63]
    joints = {
        key: (np.array(near_bottom[key]) - rest[key]).round(2).tolist()
        for key in ("leftShoulder", "relaxed", "hip")
    }
    timing = {}
    for part in ("head", "torso"):
        samples = np.array([row[part] for row in bow])
        half = np.flatnonzero(samples >= samples.max() / 2)
        timing[part] = {
            "half_down": int(half[0]),
            "peak": int(np.argmax(samples)),
            "half_up": int(half[-1]),
        }
    result = {
        "frame": 63,
        "texture": face_tracks(folder, actor),
        "joints": joints,
        "timing": timing,
    }
    if "point" in poses:
        result["max_clavicle_attachment_error"] = round(
            max(math.dist(row["base"], row["neck"]) for row in bow), 4
        )
        result["max_skull_axis_length_error"] = round(
            max(abs(v - 1) for row in bow for v in row["skullVolume"][:2]), 6
        )
        point = poses["point"][0]
        held = [row for row in point if row["lift"] >= 0.99 and row["index"] < 0.10]
        assert held[-1]["frame"] - held[0]["frame"] == len(held) - 1
        result["point_held_frames"] = [held[0]["frame"], held[-1]["frame"]]
        result["point_held_seconds"] = round((len(held) - 1) / 60, 3)
        a, b = held[0], held[60]
        result["wrist_delta_over_held_second"] = (
            (np.array(b["wrist"]) - a["wrist"]).round(2).tolist()
        )
        result["gesture_seams"] = {
            action: {
                str(f): s["gaps"] for f, s in poses[action][1].items() if "gaps" in s
            }
            for action in ("greeting", "point")
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    results = {
        actor: {
            version: summarize(args.captures / version / actor, actor)
            for version in ("old", "new")
        }
        for actor in FACES
    }
    args.out.write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
