"""Check that moving features occupy intermediate spatial positions in actual odd video frames."""

import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

cv2.setNumThreads(1)


def sample(path):
    cap = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
    assert cap.get(cv2.CAP_PROP_FPS) == 60, path
    frames = []
    while True:
        ok, img = cap.read()
        if not ok:
            break
        frames.append(cv2.cvtColor(img[:490], cv2.COLOR_BGR2GRAY))
    cap.release()
    placement = []
    cross_error = []
    # Sample one 1/30-second window every 0.133 seconds, prior to seeking any result.
    for i in range(0, len(frames) - 2, 8):
        old, mid, end = frames[i : i + 3]
        mask = np.uint8(cv2.absdiff(old, end) > 10) * 255
        mask = cv2.dilate(mask, np.ones((5, 5), np.uint8))
        points = cv2.goodFeaturesToTrack(old, 180, 0.013, 6, mask=mask)
        if points is None:
            continue
        valid = np.ones(len(points), bool)
        tracks = []
        for gray in [mid, end]:
            nxt, ok, _err = cv2.calcOpticalFlowPyrLK(
                old, gray, points, None, winSize=(15, 15), maxLevel=2
            )
            back, ok2, _ = cv2.calcOpticalFlowPyrLK(
                gray, old, nxt, None, winSize=(15, 15), maxLevel=2
            )
            valid &= (
                (ok[:, 0] == 1)
                & (ok2[:, 0] == 1)
                & (np.linalg.norm(back[:, 0] - points[:, 0], axis=1) < 0.3)
            )
            tracks.append(nxt[:, 0])
        p = points[:, 0]
        dr = tracks[1] - p
        mid_delta = tracks[0] - p
        norm = np.linalg.norm(dr, axis=1)
        valid &= norm >= 1.5
        if not valid.any():
            continue
        proj = np.sum(mid_delta[valid] * dr[valid], axis=1) / (norm[valid] ** 2)
        ortho = np.linalg.norm(mid_delta[valid] - proj[:, None] * dr[valid], axis=1)
        placement.extend(proj.tolist())
        cross_error.extend(ortho.tolist())
    p = np.array(placement)
    c = np.array(cross_error)
    assert len(p), path
    return {
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "features": len(p),
        "interior_count": int(((p >= 0.15) & (p <= 0.85) & (c <= 0.8)).sum()),
        "median_fraction": float(np.round(np.median(p), 3)),
        "p95_perp_error_px": float(np.round(np.quantile(c, 0.95), 3)),
    }


ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("root", type=Path)
ap.add_argument("out", type=Path)
args = ap.parse_args()
data = {}
for d in sorted(args.root.iterdir()):
    if not d.is_dir():
        continue
    for act in ["wave", "bow"]:
        path = d / (act + ".mp4")
        if not path.exists():
            continue
        data[d.name + "/" + act] = sample(path)
args.out.write_text(json.dumps(data, indent=2) + "\n")
