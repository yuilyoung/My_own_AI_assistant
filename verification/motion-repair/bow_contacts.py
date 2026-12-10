"""Track visible torso and shoe details through the front-camera bow independently of renderer logs."""

import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
from texture import ACTORS, top_center


def regions(reg):
    img, joints = reg["image"], reg["joints"]
    w = abs(joints[11, 0] - joints[12, 0])
    sh = joints[[11, 12]].mean(0)
    hip = joints[[23, 24]].mean(0)
    torso_h = hip[1] - sh[1]
    masks = {
        k: np.zeros(img.shape[:2], dtype=np.uint8)
        for k in ("upper_torso", "waist", "shoes")
    }
    for m, y, hh in (
        (masks["upper_torso"], sh[1] + 0.12 * torso_h, 0.43 * torso_h),
        (masks["waist"], hip[1] - 0.14 * torso_h, 0.22 * torso_h),
    ):
        cv2.rectangle(
            m,
            (round(sh[0] - 0.34 * w), round(y)),
            (round(sh[0] + 0.34 * w), round(y + hh)),
            255,
            -1,
        )
    for ankle, toe in ((27, 31), (28, 32)):
        x1, y1 = joints[ankle]
        x2, y2 = joints[toe]
        cv2.rectangle(
            masks["shoes"],
            (round(min(x1, x2) - 13), round(y1 - 2)),
            (round(max(x1, x2) + 13), round(y2 + 2)),
            255,
            -1,
        )
    return {
        k: m & (reg["alpha"] > 100).astype(np.uint8) * 255 for k, m in masks.items()
    }


def examine(path, reg):
    cap = cv2.VideoCapture(str(path))
    if cap.get(cv2.CAP_PROP_FPS) != 60.0:
        raise ValueError(path)
    ok, first = cap.read()
    if not ok:
        raise ValueError(path)
    last = cv2.cvtColor(first, cv2.COLOR_BGR2GRAY)
    nose = reg["face"][1, 0]
    x0, y0 = top_center(first, nose)
    points, labels = [], []
    for name, mask in regions(reg).items():
        corners = cv2.goodFeaturesToTrack(last, 72, 0.006, 2.5, mask=mask, blockSize=3)
        if corners is None:
            raise ValueError(f"No visible corners for {path} {name}")
        points.extend(corners)
        labels.extend([name] * len(corners))
    orig = np.asarray(points)
    current = orig.copy()
    labels = np.asarray(labels)
    previous_frame = 0
    frames = []
    for n in range(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT))):
        ok, bgr = cap.read()
        if not ok:
            raise ValueError(path)
        if n % 3:
            continue
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        moved, stat, _ = cv2.calcOpticalFlowPyrLK(
            last, gray, current, None, winSize=(17, 17), maxLevel=3
        )
        back, backstat, _ = cv2.calcOpticalFlowPyrLK(
            gray, last, moved, None, winSize=(17, 17), maxLevel=3
        )
        valid = (
            (stat[:, 0] > 0)
            & (backstat[:, 0] > 0)
            & (np.linalg.norm((back - current)[:, 0, :], axis=1) < 0.70)
        )
        orig, current, labels = orig[valid], moved[valid], labels[valid]
        last = gray
        x, y = top_center(bgr, nose)
        display = {
            "frame": n,
            "crown_y": round(float(y - y0), 3),
            "crown_x": round(float(x - x0), 3),
        }
        for name in ("upper_torso", "waist", "shoes"):
            group = labels == name
            if np.sum(group) < 6:
                display[name] = None
                continue
            delta = (current - orig)[group, 0, :]
            display[name] = {
                "points": int(np.sum(group)),
                "median_xy": np.median(delta, axis=0).astype(float).round(3).tolist(),
                "p95_displacement": round(
                    float(np.percentile(np.linalg.norm(delta, axis=1), 95)), 3
                ),
            }
        frames.append(display)
        previous_frame = n
    cap.release()
    if previous_frame < 90:
        raise ValueError(f"Too short: {path}")
    peak = max(frames, key=lambda r: r["crown_y"])
    valid = [f["shoes"]["p95_displacement"] for f in frames if f["shoes"]]
    return {
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "peak": peak,
        "max_shoe_p95_displacement": round(float(max(valid)), 3),
        "tracked_frames": len(frames),
        "last": frames[-1],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for n in ("video", "registration", "out"):
        parser.add_argument(n, type=Path)
    parser.add_argument("--actors", nargs="+", default=ACTORS)
    args = parser.parse_args()
    result = {}
    for actor in args.actors:
        with np.load(args.registration / actor / "body-front.npz") as reg:
            result[actor] = examine(args.video / actor / "bow.mp4", reg)
        print(actor, result[actor]["peak"], flush=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
