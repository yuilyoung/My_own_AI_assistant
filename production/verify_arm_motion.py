"""Verify archived sources, true decoded neutral frames and fixed-length arm tracks."""

import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(root, actor, action):
    """Recompute media/source checksums and decode every frame for one take."""
    report = json.loads((root / "arm-evidence" / actor / f"{action}.json").read_text())
    film = root / "video" / actor / f"{action}.mp4"
    if sha256(film) != report["video_sha256"]:
        raise ValueError(f"{film} differs from the registered shutter-time evidence")
    for key, folder in (("source_photos", "refs"), ("matte_sha256", "arm-sources")):
        for name, expected in report[key].items():
            path = root / folder / actor / name
            if sha256(path) != expected:
                raise ValueError(f"Source differs from its registered digest: {path}")
    frames = report["joints"]
    if [row["frame"] for row in frames] != list(range(report["frames"])):
        raise ValueError(f"Missing or reordered joint observation in {film}")
    joints = np.array([[row[name] for name in ("shoulder", "elbow", "wrist")] for row in frames])
    length = np.linalg.norm(np.diff(joints, axis=1), axis=2)
    variation = np.ptp(length, axis=0)
    if np.any(variation > 0.001):
        raise ValueError(f"Bone length changed in {film} by {variation}")
    hands = np.array([row["hand_points"] for row in frames])
    margin = float(min(hands[:, :, 0].min(), report["width"] - 1 - hands[:, :, 0].max()))
    if margin < 8:
        raise ValueError(
            f"A measured fingertip passed the camera safety margin in {film}: {margin}"
        )

    with np.load(root / "registration" / actor / "body-front.npz") as registered:
        neutral = registered["image"]
    cap = cv2.VideoCapture(str(film))
    try:
        if abs(cap.get(cv2.CAP_PROP_FPS) - 30) > 0.001:
            raise ValueError(f"Unexpected native frame rate for {film}")
        count = 0
        errors = []
        while True:
            ok, image = cap.read()
            if not ok:
                break
            if image.shape != neutral.shape:
                raise ValueError(f"Unexpected decoded size in {film}")
            if count in (0, len(frames) - 1):
                errors.append(float(np.mean(cv2.absdiff(image, neutral))))
            count += 1
    finally:
        cap.release()
    if count != len(frames) or len(errors) != 2 or max(errors) > 3.5:
        raise ValueError(
            f"Neutral cut or complete frame sequence failed: {film}, {count}, {errors}"
        )
    return {
        "actor": actor,
        "action": action,
        "sha256": report["video_sha256"],
        "decoded_frames": count,
        "fps": 30,
        "upper_arm_3d_length_span_px": round(float(variation[0]), 8),
        "forearm_3d_length_span_px": round(float(variation[1]), 8),
        "smallest_measured_hand_joint_horizontal_margin_px": round(margin, 2),
        "neutral_join_mean_absolute_rgb_error": [round(v, 3) for v in errors],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("actors", nargs="+")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    rows = [
        verify(args.root, actor, action) for actor in args.actors for action in ("wave", "point")
    ]
    result = json.dumps(rows, indent=2) + "\n"
    if args.output:
        args.output.write_text(result)
    print(result, end="")
