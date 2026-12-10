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
    for key, suffix in (
        ("cloth_matte_sha256", ".png"),
        ("hand_depth_sha256", "-depth.json"),
    ):
        for name, expected in report.get(key, {}).items():
            path = Path(__file__).with_name("arm-plates") / actor / (name + suffix)
            if sha256(path) != expected:
                raise ValueError(f"Measured photographic plate differs from recorded input: {path}")
    frames = report["joints"]
    if [row["frame"] for row in frames] != list(range(report["frames"])):
        raise ValueError(f"Missing or reordered joint observation in {film}")
    joints = np.array([[row[name] for name in ("shoulder", "elbow", "wrist")] for row in frames])
    length = np.linalg.norm(np.diff(joints, axis=1), axis=2)
    variation = np.ptp(length, axis=0)
    if np.any(variation > 0.001):
        raise ValueError(f"Bone length changed in {film} by {variation}")
    hands = np.array([row["hand_points"] for row in frames])
    hand_evidence = {}
    if "hand_depth_from_wrist" in frames[0]:
        depth = np.array([row["hand_depth_from_wrist"] for row in frames])
        spatial = np.dstack([hands, depth])
        parents = np.arange(20).reshape(5, 4)
        parents[:, 0] = 0
        finger_lengths = np.linalg.norm(spatial[:, 1:] - spatial[:, parents.ravel()], axis=2)
        span = float(np.max(np.ptp(finger_lengths, axis=0)))
        if span > 0.004:
            raise ValueError(f"Phalanx length changes during {film}: {span}")
        hand_evidence["maximum_phalanx_3d_length_span_px"] = round(span, 4)
    projected = np.linalg.norm(joints[:, 2, :2] - joints[:, 1, :2], axis=1)
    margin = float(min(hands[:, :, 0].min(), report["width"] - 1 - hands[:, :, 0].max()))
    if margin < 8:
        raise ValueError(
            f"A measured fingertip passed the camera safety margin in {film}: {margin}"
        )

    with np.load(root / "registration" / actor / "body-front.npz") as registered:
        neutral = registered["image"]
        background = registered["background"].astype(np.int16)
    wrist = joints[:, 2, :2]
    acceleration = np.linalg.norm(np.diff(wrist, n=2, axis=0), axis=1)
    if acceleration.max() > 1.1:
        raise ValueError(f"Sudden wrist reversal at camera edge in {film}")
    if report["fps"] != 60 or any(
        abs(row["seconds"] * 60 - index) > 0.00001 for index, row in enumerate(frames)
    ):
        raise ValueError(f"Expected independent 60 Hz poses in {film}")
    finger_speed = np.max(np.linalg.norm(np.diff(hands, axis=0), axis=2), axis=1)
    active_pixel_counts = [[], []]
    bridge_coverage = []
    offsets = np.array([(x, y) for x in (-1, 0, 1) for y in (-1, 0, 1)])

    cap = cv2.VideoCapture(str(film))
    try:
        if abs(cap.get(cv2.CAP_PROP_FPS) - 60) > 0.001:
            raise ValueError(f"Unexpected native frame rate for {film}")
        count = 0
        errors = []
        previous = None
        while True:
            ok, image = cap.read()
            if not ok:
                break
            if image.shape != neutral.shape:
                raise ValueError(f"Unexpected decoded size in {film}")
            if count in (0, len(frames) - 1):
                errors.append(float(np.mean(cv2.absdiff(image, neutral))))
            if count >= len(frames):
                raise ValueError(f"Unexpected surplus decoded frame in {film}")
            # Sample the actual sleeve, seam and heel of the palm. A gap
            # exposes the neutral gray stage across a run of these samples.
            elbow_ray = joints[count, 1, :2] - wrist[count]
            palm_ray = hands[count, 9] - wrist[count]
            ray = np.vstack(
                [
                    np.arange(7)[:, None] * elbow_ray / np.linalg.norm(elbow_ray),
                    np.arange(1, 8)[:, None] * palm_ray / np.linalg.norm(palm_ray),
                ]
            )
            xy = np.rint(wrist[count] + ray).astype(int)[:, None] + offsets
            y, x = xy[:, :, 1], xy[:, :, 0]
            contrast = np.max(np.abs(image[y, x] - background[y, x]), axis=(1, 2))
            bridge_coverage.append(float(np.mean(contrast > 8)))

            if previous is not None and finger_speed[count - 1] > 0.5:
                pair = hands[count - 1 : count + 1].reshape(-1, 2)
                left, top = np.floor(pair.min(0)).astype(int) - 3
                right, bottom = np.ceil(pair.max(0)).astype(int) + 4
                crop = np.s_[max(top, 0) : bottom, max(left, 0) : right]
                difference = cv2.absdiff(previous[crop], image[crop])
                active_pixel_counts[count % 2].append(int((difference.max(axis=2) > 6).sum()))
            previous = image
            count += 1
    finally:
        cap.release()
    if count != len(frames) or len(errors) != 2 or max(errors) > 3.5:
        raise ValueError(
            f"Neutral cut or complete frame sequence failed: {film}, {count}, {errors}"
        )
    if any(len(counts) < 20 or min(counts) < 24 for counts in active_pixel_counts):
        raise ValueError(f"Missing visible native in-between hand poses in {film}")
    if min(bridge_coverage) < 0.70:
        raise ValueError(f"Decoded cuff-to-palm bridge opens in {film}")
    return {
        "actor": actor,
        "action": action,
        "sha256": report["video_sha256"],
        "decoded_frames": count,
        "fps": 60,
        "maximum_projected_wrist_acceleration_px_per_frame2": round(float(acceleration.max()), 3),
        "native_moving_intervals_checked_even_odd": [len(v) for v in active_pixel_counts],
        "fewest_changed_hand_pixels_even_odd": [min(v) for v in active_pixel_counts],
        "minimum_decoded_cuff_to_palm_foreground_fraction": round(min(bridge_coverage), 3),
        "upper_arm_3d_length_span_px": round(float(variation[0]), 8),
        "forearm_3d_length_span_px": round(float(variation[1]), 8),
        "smallest_measured_hand_joint_horizontal_margin_px": round(margin, 2),
        "shortest_projected_forearm_fraction_of_3d_length": round(
            float(projected.min() / length[0, 1]), 4
        ),
        **hand_evidence,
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
