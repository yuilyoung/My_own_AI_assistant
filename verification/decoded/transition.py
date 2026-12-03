"""Measure motion-compensated texture shifts in the face and upper garment at successive shutters."""

import hashlib
import json
import sys
from pathlib import Path

import cv2
import numpy as np

cv2.setNumThreads(1)
root, out = map(Path, sys.argv[1:3])
out.mkdir(exist_ok=True, parents=True)
names = sys.argv[3:] or ["hana", "doyun", "isol", "jihu", "seorin", "hyeonu"]
for actor in names:
    for action in ("bow", "greeting"):
        p = root / actor / (action + ".mp4")
        if not p.is_file():
            continue
        cap = cv2.VideoCapture(str(p))
        n = round(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        rows = []
        flow = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
        flow.setFinestScale(0)
        prev = None
        col = None
        xx, yy = np.meshgrid(np.arange(384, dtype=np.float32), np.arange(298, dtype=np.float32))
        for i in range(n):
            ok, im = cap.read()
            if not ok:
                raise RuntimeError(p)
            im = im[:298]
            g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
            if prev is not None:
                displacement = flow.calc(g, prev, None)
                warped = cv2.remap(
                    col,
                    xx + displacement[:, :, 0],
                    yy + displacement[:, :, 1],
                    cv2.INTER_LINEAR,
                    borderMode=cv2.BORDER_REPLICATE,
                )
                d = np.abs(warped.astype(np.float32) - im).mean(2)
                bg = np.median(np.concatenate([im[:, 6:17], im[:, -17:-6]], axis=1), axis=1)
                mask = (
                    (np.abs(im.astype(np.float32) - bg[:, None]).mean(2) > 13)
                    & (xx > 90)
                    & (xx < 300)
                    & (yy > 17)
                )
                # Erode the actor matte by one pixel to reduce dark-on-bright rim noise.
                mask = cv2.erode(mask.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
                ds = d[mask]
                rows.append(
                    [
                        i,
                        round(float(np.mean(ds)), 2),
                        round(float(np.quantile(ds, 0.95)), 2),
                        round(float(np.mean(ds > 18)) * 100, 2),
                    ]
                )
            prev = g
            col = im
        cap.release()
        (out / f"{actor}-{action}-transition.json").write_text(
            json.dumps(
                {
                    "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                    "columns": [
                        "to_frame",
                        "mean residual after optical flow alignment",
                        "95th percentile absolute RGB residual",
                        "percent of actor pixels residual above 18",
                    ],
                    "rows": rows,
                },
                separators=(",", ":"),
            )
            + "\n"
        )
        print(actor, action, sorted(rows, key=lambda s: -s[3])[:6], flush=True)
