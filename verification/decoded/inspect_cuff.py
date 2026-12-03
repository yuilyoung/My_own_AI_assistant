"""Flag continuous palm-coloured regions separated from the rest of the actor."""

import hashlib
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from qa_landmarks import landmark_at

cv2.setNumThreads(1)
source, out = map(Path, sys.argv[1:3])
names = sys.argv[3:] or ("hana", "doyun", "isol", "jihu", "seorin", "hyeonu")
for n in names:
    for action in ("wave", "point"):
        p = source / n / (action + ".mp4")
        met = out / "metrics" / f"{n}-{action}.json"
        if not p.exists() or not met.exists():
            continue
        r = json.loads(met.read_text())
        samples = [x for x in r["samples"] if "wrist" in x]
        c = cv2.VideoCapture(str(p))
        records = []
        for f in range(r["frames"]):
            ok, im = c.read()
            assert ok
            wrist = landmark_at(samples, f, "wrist")
            finger = landmark_at(samples, f, "index")
            centre = 0.28 * wrist + 0.72 * finger
            xx, yy = np.mgrid[0:384, 0:640]
            near = ((xx.T - centre[0]) ** 2 + (yy.T - centre[1]) ** 2) < 29**2
            a = im.astype("float32")
            bg = np.median(np.concatenate([a[:, 1:12], a[:, -12:-1]], axis=1), axis=1)
            delta = np.max(np.abs(a - bg[:, None]), axis=2)
            _, cr, cb = cv2.split(cv2.cvtColor(im, cv2.COLOR_BGR2YCrCb))
            skin = (cr >= 135) & (cr < 176) & (cb >= 79) & (cb < 134) & near
            fractions = []
            for threshold in (9, 16, 24):
                fg = (delta >= threshold).astype("uint8")
                fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
                _, labels, stats, _ = cv2.connectedComponentsWithStats(fg)
                if len(stats) < 2:
                    fractions.append(0.0)
                    continue
                actor = 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])
                fractions.append(
                    round(
                        float(np.sum(skin & (labels == actor)) / max(1, np.sum(skin))),
                        3,
                    )
                )
            records.append([f, int(np.sum(skin)), *fractions])
        c.release()
        result = {
            "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
            "columns": [
                "frame",
                "skin pixels near moving cuff",
                "fraction connected at RGB threshold 9",
                "fraction connected at threshold 16",
                "fraction connected at threshold 24",
            ],
            "rows": records,
        }
        (out / f"{n}-{action}-cuff.json").write_text(
            json.dumps(result, separators=(",", ":")) + "\n"
        )
        print(
            n,
            action,
            "disconnected on >=2 thresholds",
            [(v[0], v[3]) for v in records if v[1] > 100 and v[3] < 0.45],
            flush=True,
        )
