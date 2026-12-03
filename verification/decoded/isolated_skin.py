"""Find small detached skin-coloured fragments below the chest of full-body bows."""

import hashlib
import json
import sys
from pathlib import Path

import cv2
import numpy as np

cv2.setNumThreads(1)
source, out = map(Path, sys.argv[1:3])
names = sys.argv[3:] or ("hana", "seorin", "doyun", "isol", "hyeonu", "jihu")
for n in names:
    for act in ("bow", "greeting"):
        p = source / n / (act + ".mp4")
        if not p.exists():
            continue
        c = cv2.VideoCapture(str(p))
        rows = []
        for f in range(round(c.get(cv2.CAP_PROP_FRAME_COUNT))):
            ok, im = c.read()
            assert ok
            crop = im[226:456]
            bg = np.median(np.concatenate([crop[:, 11:26], crop[:, -26:-11]], axis=1), axis=1)
            dist = np.abs(crop.astype(np.float32) - bg[:, None]).max(2)
            circle = (dist >= 10).astype(np.uint8)
            circle = cv2.morphologyEx(circle, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
            num, lab, stat, cen = cv2.connectedComponentsWithStats(circle)
            _, cr, cb = cv2.split(cv2.cvtColor(crop, cv2.COLOR_BGR2YCrCb))
            sk = (cr >= 134) & (cr <= 174) & (cb < 133) & (cb > 80)
            defects = []
            for i in range(1, num):
                x, y, w, h, area = stat[i]
                if 3 < area < 425 and 45 < x < 339 and y > 20 and y + h < 226:
                    pixels = lab == i
                    ks = int(np.sum(sk & pixels))
                    if ks > max(3, area * 0.22):
                        defects.append([int(x), int(y + 226), int(w), int(h), ks])
            rows.append({"f": f, "components": defects})
        c.release()
        (out / f"{n}-{act}-floating.json").write_text(
            json.dumps(
                {"sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "rows": rows},
                separators=(",", ":"),
            )
            + "\n"
        )
        print(
            n,
            act,
            [(r["f"], r["components"]) for r in rows if r["components"]][:4],
            "total flagged",
            sum(bool(r["components"]) for r in rows),
            flush=True,
        )
