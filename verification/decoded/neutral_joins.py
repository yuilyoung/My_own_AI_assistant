"""Compare local neutral first/last hand and face regions per take as seen in the app."""

import hashlib
import json
import sys
from pathlib import Path

import cv2
import numpy as np

cv2.setNumThreads(1)
source, out = map(Path, sys.argv[1:3])


def read(p, f):
    c = cv2.VideoCapture(str(p))
    c.set(cv2.CAP_PROP_POS_FRAMES, f)
    ok, im = c.read()
    c.release()
    if not ok:
        raise RuntimeError(p)
    return im


def cropdelta(im, ref, c, w, h):
    x, y = np.round(c).astype(int)
    x0, x1 = max(0, x - w // 2), min(im.shape[1], x + w // 2 + 1)
    y0, y1 = max(0, y - h // 2), min(im.shape[0], y + h // 2 + 1)
    aa = im[y0:y1, x0:x1].astype("float32")
    bb = ref[y0:y1, x0:x1].astype("float32")
    diff = np.mean(np.abs(aa - bb), axis=2)
    return {
        "area_px": int(diff.size),
        "q90_abs_rgb": round(float(np.quantile(diff, 0.90)), 2),
        "changed_over_16_px": int(np.sum(diff > 16)),
        "avg_abs_rgb": round(float(np.mean(diff)), 2),
    }


for n in sys.argv[3:] or ["hana", "doyun", "isol", "jihu", "seorin", "hyeonu"]:
    ref = source / n / "idle.mp4"
    m = out / "metrics" / f"{n}-idle.json"
    if not (ref.is_file() and m.is_file()):
        continue
    idle = read(ref, 0)
    p = json.loads(m.read_text())["samples"][0]
    hand = np.array(p["index"]) * 0.55 + np.array(p["wrist"]) * 0.45
    face = p["nose"]
    for a in ("wave", "point", "bow", "dialogue", "intro", "nod", "tilt", "greeting"):
        src = source / n / (a + ".mp4")
        m = out / "metrics" / f"{n}-{a}.json"
        if not (src.is_file() and m.is_file()):
            continue
        inf = json.loads(m.read_text())
        count = inf["frames"]
        rows = {}
        for k, f in [("first", 0), ("last", count - 1)]:
            im = read(src, f)
            rows[k] = {
                "hand": cropdelta(im, idle, hand, 76, 84),
                "face": cropdelta(im, idle, face, 84, 105),
            }
        (out / (n + "-" + a + "-joins.json")).write_text(
            json.dumps(
                {
                    "sha256": inf["sha256"],
                    "idle_sha256": hashlib.sha256(ref.read_bytes()).hexdigest(),
                    "hand_center": hand.tolist(),
                    "face_center": face,
                    **rows,
                },
                separators=(",", ":"),
            )
            + "\n"
        )
