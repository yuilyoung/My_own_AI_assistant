"""Plot the actual encoded audio envelope and independently measured lip motion."""

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

here = Path(__file__).resolve().parent
ids = ["hana", "isol", "seorin", "doyun", "jihu", "hyeonu"]
actions = ("greeting", "intro", "dialogue")
W = 1476
H = 1050
out = Image.new("RGB", (W, H), "white")
draw = ImageDraw.Draw(out)


def line(coords, color, width=2):
    if len(coords) > 1:
        draw.line(coords, fill=color, width=width)


draw.text((40, 12), "Encoded Korean speech and measured lip opening  |  30 fps", fill="#171e2c")
line([(40, 44), (82, 44)], "#7a8493")
draw.text((90, 36), "AAC loudness", fill="#424850")
line([(232, 44), (274, 44)], "#006a8e")
draw.text((284, 36), "H.264 lip aperture", fill="#006a8e")
for row, actor in enumerate(ids):
    for col, action in enumerate(actions):
        x = 40 + col * 482
        y = 65 + row * 162
        p = here / "measured" / (actor + "-" + action + ".npz")
        if not p.exists():
            continue
        d = np.load(p)
        db = d["db"]
        lip = d["landmark_gap"]
        n = len(db)
        meta = json.loads((p.with_suffix(".json")).read_text())
        fps = meta["fps"]
        q = np.percentile(db, 88)
        env = np.clip((db - q + 38) / 38, 0, 1)
        a, b = np.nanpercentile(lip, [10, 95])
        signal = np.clip((lip - a) / max(b - a, 0.001), 0, 1)
        draw.text((x, y), actor.title() + " / " + action, fill="#192332")
        draw.line([(x, y + 109), (x + 446, y + 109)], fill="#b2b8c0")
        for second in range(0, int(n / fps) + 1):
            pos = x + min(second * fps / (n - 1), 1) * 446
            draw.line([(pos, y + 25), (pos, y + 112)], fill="#e4e8ec")
            if second % 2 == 0:
                draw.text((pos, y + 114), str(second) + "s", fill="#55616f")
        for points, clr, wt in [(env, "#7a8493", 1), (signal, "#006a8e", 2)]:
            coords = []
            for i, z in enumerate(points):
                if not np.isfinite(z):
                    line(coords, clr, wt)
                    coords = []
                    continue
                coords.append((x + i * 446 / (n - 1), y + 109 - 80 * z))
            line(coords, clr, wt)
out.save(here / "speech-time-traces.png", optimize=True)
