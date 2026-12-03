"""Report potential physical fingertip clipping at both viewport edges, at every shutter."""

import hashlib
import json
import sys
from pathlib import Path

import cv2
import numpy as np

cv2.setNumThreads(1)
source, out = map(Path, sys.argv[1:3])
out.mkdir(exist_ok=True, parents=True)
for n in sys.argv[3:] or ["hana", "doyun", "isol", "jihu", "seorin", "hyeonu"]:
    for a in ("wave", "point"):
        p = source / n / (a + ".mp4")
        if not p.exists():
            continue
        v = cv2.VideoCapture(str(p))
        rows = []
        for f in range(round(v.get(cv2.CAP_PROP_FRAME_COUNT))):
            ok, im = v.read()
            if not ok:
                raise RuntimeError(p)
            _, u, z = cv2.split(cv2.cvtColor(im, cv2.COLOR_BGR2YCrCb))
            sel = (u[90:385] >= 136) & (u[90:385] < 178) & (z[90:385] > 75) & (z[90:385] < 133)
            x = np.where(sel[:, 0:104])[1]
            rx = np.where(sel[:, -105:])[1]
            edges = int(sel[:, 0].sum() + sel[:, -1].sum())
            left = int(x.min()) if x.size else 105
            right = int(104 - rx.max()) if rx.size else 105
            rows.append([f, left, right, edges])
        v.release()
        res = {
            "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
            "columns": [
                "frame",
                "left margin px (capped at 105)",
                "right margin px (capped at 105)",
                "hand coloured edge pixels",
            ],
            "rows": rows,
        }
        (out / (n + "-" + a + "-edges.json")).write_text(
            json.dumps(res, separators=(",", ":")) + "\n"
        )
        print(
            n,
            a,
            "min margins",
            min(k[1] for k in rows),
            min(k[2] for k in rows),
            "clipped",
            [(k[0], k[3]) for k in rows if k[3] >= 2],
        )
