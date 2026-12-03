import json
import sys
from pathlib import Path

import numpy as np

root = Path(sys.argv[1])
cs = ["hana", "doyun", "isol", "jihu", "seorin", "hyeonu"]


def metric(i, action):
    rows = i["samples"]
    first = rows[0]
    assert first

    def seq(k):
        return [(r["f"], r[k]) for r in rows if k in r]

    values = {"fps": i["fps"], "frames": i["frames"]}
    if not "shoulder" in first:
        return values
    for name, typ in [
        ("shoulder_drop", "shoulder"),
        ("hip_drop", "hip"),
        ("nose_drop", "nose"),
    ]:
        obs = seq(typ)
        hi = max(obs, key=lambda k: k[1][1])
        values[name + "_px"] = round(hi[1][1] - first[typ][1], 1)
        values[name + "_frame"] = hi[0]
    area = seq("skin_area")
    values["hand_area"] = {str(f): v for f, v in area}
    sel = [r for r in rows if 9 <= r["f"] <= 25 and "skin_area" in r]
    m = [r for r in sel if r["skin_area"] > 20]
    if m:
        k = min(m, key=lambda k: k["skin_area"])
        v = first["skin_area"]
        values["min_rising_palm"] = [
            k["f"],
            k["skin_area"],
            v,
            round(k["skin_area"] / max(1, v), 2),
        ]
    values["max_bg_edge_step"] = max([v for f, v in seq("margin_step")], default=0)
    details = seq("head_detail_q90")
    k = min(
        [(f, v) for f, v in details if 10 <= f <= 24],
        key=lambda p: p[1],
        default=(0, 0),
    )
    values["head_detail"] = [
        k[0],
        k[1],
        details[0][1],
        round(k[1] / max(0.001, details[0][1]), 2),
    ]
    chins = [
        np.linalg.norm(np.array(r["chin_xy"]) - r["shoulder"])
        for r in rows
        if "chin_xy" in r and "shoulder" in r
    ]
    if chins:
        values["visible_chin_to_shoulder_px"] = np.round(
            np.quantile(chins, [0.05, 0.95]), 1
        ).tolist()
    for ch in ["eye_span", "eye_mouth", "face_wh", "mouth_open", "silhouette_bottom"]:
        z = seq(ch)
        if z:
            a = np.array([v for f, v in z])
            values[ch + "_quantile"] = np.round(np.quantile(a, [0.05, 0.95], axis=0), 1).tolist()
    return values


summary = {}
for n in cs:
    summary[n] = {}
    for action in [
        "bow",
        "greeting",
        "wave",
        "point",
        "dialogue",
        "idle",
        "intro",
        "nod",
        "tilt",
    ]:
        p = root / f"{n}-{action}.json"
        if p.is_file():
            summary[n][action] = metric(json.loads(p.read_text()), action)
    dst = root.parent / "summary.json"
    dst.write_text(json.dumps(summary, indent=2) + "\n")
    for action in ("wave", "point", "bow", "idle", "dialogue"):
        if action in summary[n]:
            r = summary[n][action]
            print(
                n,
                action,
                r.get("min_rising_palm"),
                r.get("head_detail"),
                r.get("shoulder_drop_px"),
                r.get("shoulder_drop_frame"),
                r.get("max_bg_edge_step"),
                r.get("eye_span_quantile"),
                r.get("mouth_open_quantile"),
            )
