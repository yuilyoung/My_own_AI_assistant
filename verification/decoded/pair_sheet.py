import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw
from qa_landmarks import landmark_at

qa = Path(__file__).resolve().parent
name, action = sys.argv[1:3]
after = Path(sys.argv[3]) if len(sys.argv) > 3 else qa.parent / "video"
phases = ["before", "after"]
out = qa / "comparisons"
out.mkdir(exist_ok=True)
both = []
for phase in phases:
    path = (qa / "before/encoded" if phase == "before" else after) / name / (action + ".mp4")
    raw = json.loads((qa / phase / "metrics" / f"{name}-{action}.json").read_text())
    rows = [s for s in raw["samples"] if "wrist" in s]
    fs = list(range(6, min(32, raw["frames"] - 1) + 1, 2)) + [44, 54, 61, 63, 65, 73]
    dims = (6 * 126, ((len(fs) + 5) // 6) * 132)
    sheet = Image.new("RGB", dims, "white")
    dr = ImageDraw.Draw(sheet)
    v = cv2.VideoCapture(str(path))
    for k, f in enumerate(fs):
        if f >= raw["frames"]:
            continue
        v.set(cv2.CAP_PROP_POS_FRAMES, f)
        ok, im = v.read()
        if not ok:
            continue

        if action in ["wave", "point"]:
            c = (
                0.36 * landmark_at(rows, f, "wrist")
                + 0.25 * landmark_at(rows, f, "index")
                + 0.39 * landmark_at(rows, f, "elbow")
            )
            sz = 135
        else:
            c = 0.85 * landmark_at(rows, f, "nose") + 0.15 * landmark_at(rows, f, "shoulder")
            sz = 147
        x, y = np.clip(np.round(c - sz / 2).astype(int), [0, 0], [384 - sz, 640 - sz])
        tile = Image.fromarray(cv2.cvtColor(im[y : y + sz, x : x + sz], cv2.COLOR_BGR2RGB)).resize(
            (124, 116)
        )
        x0 = k % 6 * 126
        y0 = k // 6 * 132
        sheet.paste(tile, (x0, y0 + 13))
        dr.text((x0 + 3, y0 + 1), f"{phase} F{f}", fill="black")
    v.release()
    sheet.save(out / f"{name}-{action}-{phase}.jpg", quality=90)
    both.append(sheet)
