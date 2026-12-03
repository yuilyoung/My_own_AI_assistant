"""Compare occupied neutral fingertip pixels to the same scene position at gesture apex."""

import hashlib
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

cv2.setNumThreads(1)
source, out = map(Path, sys.argv[1:3])
names = sys.argv[3:] or ["hana", "doyun", "isol", "jihu", "seorin", "hyeonu"]
canvas = Image.new("RGB", (len(names) * 139, 3 * 142), "white")
dr = ImageDraw.Draw(canvas)


def skin(im):
    _, cr, cb = cv2.split(cv2.cvtColor(im, cv2.COLOR_BGR2YCrCb))
    return (cr >= 135) & (cr < 176) & (cb >= 79) & (cb < 134)


for ai, n in enumerate(names):
    for ka, a in enumerate(("wave", "point")):
        path = source / n / (a + ".mp4")
        meta = out / "metrics" / f"{n}-{a}.json"
        if not path.exists() or not meta.exists():
            continue
        samples = json.loads(meta.read_text())["samples"]
        s = samples[0]
        center = np.round(np.array(s["index"]) * 0.68 + np.array(s["wrist"]) * 0.32).astype(int)
        x, y = np.clip(center - 35, [0, 0], [384 - 70, 640 - 70])
        v = cv2.VideoCapture(str(path))
        ok, im = v.read()
        assert ok
        idle = im[y : y + 70, x : x + 70].copy()
        sy, sx = np.mgrid[:70, :70]
        keep = skin(idle) & (np.hypot(sx - 35, sy - 35) < 26)
        # Discard isolated neutral compression noise and areas farther from the fingers.
        _, labels, stats, centroids = cv2.connectedComponentsWithStats(keep.astype("uint8"))
        idx = 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])
        keep = labels == idx
        report = []
        for f in (38, 40, 42, 44, 46, 48, 50):
            v.set(cv2.CAP_PROP_POS_FRAMES, f)
            ok, im = v.read()
            assert ok
            curr = im[y : y + 70, x : x + 70]
            overlap = keep & skin(curr)
            d = np.mean(abs(curr.astype("float32") - idle), axis=2)
            matched_skin = overlap & (d <= 14)
            area = int(matched_skin.sum())
            report.append(
                [
                    f,
                    area,
                    int(overlap.sum()),
                    int(keep.sum()),
                    round(area / max(1, keep.sum()), 3),
                ]
            )
            if f == 40:
                for ri, frame, lab in [
                    (0, idle, "neutral"),
                    (ka + 1, curr, a + " F40"),
                ]:
                    tile = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)).resize(
                        (128, 123)
                    )
                    px = ai * 139
                    py = ri * 142
                    dr.text((px + 1, py + 2), n + " " + lab, fill="black")
                    canvas.paste(tile, (px, py + 17))
        v.release()
        (out / f"{n}-{a}-rest-site.json").write_text(
            json.dumps(
                {
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    "crop_top_left": [int(x), int(y)],
                    "columns": [
                        "frame",
                        "old skin matching within mean RGB 14",
                        "remaining skin-colour pixels",
                        "neutral skin pixels",
                        "fraction matching old rest hand",
                    ],
                    "rows": report,
                },
                separators=(",", ":"),
            )
            + "\n"
        )
        print(n, a, "rest site neutral skin matching", report[1], flush=True)
canvas.save(out / "all-rest-hands.webp", quality=95, method=4)
