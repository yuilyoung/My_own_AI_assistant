"""Measure shoe anchoring against f0 with bidirectional optical flow on shoe details."""

import json
import sys
from pathlib import Path

import cv2
import numpy as np

cv2.setNumThreads(1)
source, out = map(Path, sys.argv[1:3])
names = sys.argv[3:] or ["hana", "doyun", "isol", "jihu", "seorin", "hyeonu"]
for n in names:
    for p in (source / n).glob("*.mp4"):
        met = out / "metrics" / f"{n}-{p.stem}.json"
        if not met.exists():
            continue
        raw = json.loads(met.read_text())
        ff = {s["f"] for s in raw["samples"]}
        cap = cv2.VideoCapture(str(p))
        prev = None
        records = []
        for f in range(raw["frames"]):
            if not cap.grab():
                break
            if f not in ff:
                continue
            ok, im = cap.retrieve()
            gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
            if f == 0:
                prev = gray
                mask = np.zeros_like(gray)
                ank = raw["samples"][0].get("ankles_y", [560, 565])
                a = np.clip(np.round(np.mean(ank)).astype(int), 510, 616)
                # Restrict to the shoe and upper outsole, removing floor cast shadows.
                mask[max(510, a - 8) : min(636, a + 33), 63:322] = 255
                features = cv2.goodFeaturesToTrack(gray, 80, 0.012, 2.5, mask=mask, blockSize=5)
                if features is None:
                    break
            if f == 0:
                records.append([f, len(features), 0.0, 0.0])
                continue
            nxt, valid, _ = cv2.calcOpticalFlowPyrLK(
                prev, gray, features, None, winSize=(17, 17), maxLevel=3
            )
            back, valid2, _ = cv2.calcOpticalFlowPyrLK(
                gray, prev, nxt, None, winSize=(17, 17), maxLevel=3
            )
            fb = np.linalg.norm(features - back, axis=(1, 2))
            keep = (valid.ravel() == 1) & (valid2.ravel() == 1) & (fb < 0.6)
            if keep.sum() < 4:
                continue
            norms = np.linalg.norm(features[keep] - nxt[keep], axis=(1, 2))
            records.append(
                [
                    f,
                    int(keep.sum()),
                    round(float(np.median(norms)), 2),
                    round(float(np.quantile(norms, 0.9)), 2),
                ]
            )
        cap.release()
        (out / f"{n}-{p.stem}-shoes.json").write_text(
            json.dumps(
                {
                    "sha256": raw["sha256"],
                    "columns": [
                        "f",
                        "matched corners",
                        "median displacement px",
                        "90th percentile displacement px",
                    ],
                    "rows": records,
                },
                separators=(",", ":"),
            )
            + "\n"
        )
