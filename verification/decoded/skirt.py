"""Trace the actual raspberry pleats and navy midi hems in the two final camera plates."""

import hashlib
import json
import sys
from pathlib import Path

import cv2
import numpy as np

cv2.setNumThreads(1)
source, out = map(Path, sys.argv[1:3])
for n in ("hana", "seorin"):
    for p in (source / n).glob("*.mp4"):
        if p.stem not in (
            "wave",
            "point",
            "bow",
            "greeting",
            "intro",
            "dialogue",
            "nod",
            "tilt",
            "idle",
        ):
            continue
        cap = cv2.VideoCapture(str(p))
        rows = []
        for f in range(round(cap.get(cv2.CAP_PROP_FRAME_COUNT))):
            ok, im = cap.read()
            assert ok
            hue, sat, val = cv2.split(cv2.cvtColor(im, cv2.COLOR_BGR2HSV))
            if n == "hana":
                mask = ((hue > 155) | (hue < 3)) & (sat > 83) & (val > 61) & (val < 187)
                top, bottom = 245, 465
            else:
                mask = (hue > 100) & (hue < 140) & (sat > 60) & (val < 75)
                top, bottom = 332, 550
            crop = mask[top:bottom, 81:314].astype(np.uint8)
            crop = cv2.morphologyEx(crop, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
            _, lab, stats, _ = cv2.connectedComponentsWithStats(crop)
            idx = 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])
            part = lab == idx
            yy, xx = np.where(part)
            assert yy.size > 1500
            # Sample central columns only, excluding fingers, side closures and shadows.
            xlo, xhi = np.quantile(xx, [0.28, 0.72]).astype(int)
            ends = []
            for x in range(xlo, xhi):
                vals = np.flatnonzero(part[:, x])
                if vals.size:
                    ends.append(vals[-1] + top)
            hem = round(float(np.median(ends)), 1)
            scan = int(hem) - top - 28
            indices = np.flatnonzero(part[scan])
            width = int(np.ptp(indices) + 1) if len(indices) else None
            rows.append([f, hem, width])
        cap.release()
        (out / f"{n}-{p.stem}-hem.json").write_text(
            json.dumps(
                {
                    "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                    "columns": ["f", "central hem y px", "width 28px above hem"],
                    "rows": rows,
                },
                separators=(",", ":"),
            )
            + "\n"
        )
