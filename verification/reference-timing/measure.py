"""Track eye-line and shoulder-area rotation in the decoded, fixed-camera takes."""

import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np


def trace(path, registered):
    cap = cv2.VideoCapture(str(path))
    ok, first = cap.read()
    if not ok:
        raise ValueError(path)
    gray = cv2.cvtColor(first, cv2.COLOR_BGR2GRAY)
    face = registered["face"]
    x, y = face[[33, 263]].mean(0).round().astype(int)
    sh = registered["joints"][[11, 12]]
    sx, sy = sh.mean(0).round().astype(int)
    angles = []
    masks = []
    for cx, cy, width, height in [
        (x, y, 17, 16),
        (sx, sy + 19, round(abs(sh[0, 0] - sh[1, 0]) * 0.36), 17),
    ]:
        mask = np.zeros_like(gray)
        mask[cy - height : cy + height, cx - width : cx + width] = 255
        pts = cv2.goodFeaturesToTrack(gray, 50, 0.008, 2, mask=mask)
        masks.append(pts)
    for i in range(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT))):
        ok, frame = cap.read()
        if not ok:
            raise ValueError(path)
        if i % 3:
            continue
        current = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        sample = []
        for pts in masks:
            q, good, _ = cv2.calcOpticalFlowPyrLK(gray, current, pts, None)
            back, valid, _ = cv2.calcOpticalFlowPyrLK(current, gray, q, None)
            use = (
                (good[:, 0] > 0)
                & (valid[:, 0] > 0)
                & (np.linalg.norm(back[:, 0] - pts[:, 0], axis=1) < 0.7)
            )
            if use.sum() < 6:
                raise ValueError((path, i))
            m, _ = cv2.estimateAffinePartial2D(pts[use], q[use], method=cv2.LMEDS)
            sample.append(round(float(np.degrees(np.arctan2(m[1, 0], m[0, 0]))), 2))
        angles.append(sample)
    cap.release()
    a = np.array(angles)
    peak = np.argmax(np.abs(a[:, 0] - a[:, 1]))
    return dict(
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        peak_frame=int((peak + 1) * 3),
        head_and_chest_degrees=angles[peak],
        angle_difference_degrees=round(abs(angles[peak][0] - angles[peak][1]), 2),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for field in ("before", "after", "registration", "output"):
        p.add_argument(field, type=Path)
    a = p.parse_args()
    cv2.setNumThreads(1)
    result = {}
    for who in ("hana", "isol", "seorin", "doyun", "jihu", "hyeonu"):
        with np.load(a.registration / who / "body-front.npz") as reg:
            for action in ("idle", "dialogue"):
                name = f"{who}/{action}.mp4"
                result[name] = [trace(d / name, reg) for d in [a.before, a.after]]
    a.output.write_text(json.dumps(result, indent=2) + "\n")
