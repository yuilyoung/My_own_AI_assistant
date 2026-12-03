"""Measure the moving-side silhouette on every displayed shutter in an encoded film."""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

cv2.setNumThreads(1)
ap = argparse.ArgumentParser()
ap.add_argument("root", type=Path)
ap.add_argument("out", type=Path)
ap.add_argument("actors", nargs="*")
opt = ap.parse_args()


def rd(x):
    return round(float(x), 1)


def inspect_frame(im, near):
    h, _w = im.shape[:2]
    wr, el, tip = near
    # A studio plate is smooth away from the cast. At a fixed row, take the median
    # between clean patches at the two outer borders. Pick components near the forearm.
    bg = np.median(np.concatenate([im[:, 1:12], im[:, -12:-1]], axis=1), axis=1)
    delta = np.abs(im.astype("float32") - bg[:, None]).mean(axis=2)
    matte = (bg.mean(axis=1)[:, None] - im.mean(axis=2) > 25).astype("uint8")
    nc, lab, stat, cen = cv2.connectedComponentsWithStats(matte)
    body = 1 + np.argmax(stat[1:, cv2.CC_STAT_AREA])
    extras = []
    for c in range(1, nc):
        x, y, bw, bh, area = stat[c]
        if c == body or area < 5 or area > 500 or min(y, h - y) < 10:
            continue
        a = cen[c]
        t = np.clip(np.dot(a - wr, el - wr) / max(1, np.sum((el - wr) ** 2)), 0, 1)
        nearest = min(np.linalg.norm(a - (wr + t * (el - wr))), np.linalg.norm(a - tip))
        delta[lab == c]
        # Only neutral-coloured dark clothing islands below the estimated wrist.
        cmean = im[lab == c].mean(axis=0)
        drop = float(np.median(bg[y : y + bh].mean(1)) - cmean.mean())
        if (
            nearest < 48
            and a[1] > wr[1] + 3
            and a[1] < wr[1] + 56
            and 5 <= area < 150
            and drop >= 30
            and np.ptp(cmean) < 26
        ):
            extras.append([int(x), int(y), int(bw), int(bh), int(area), int(drop)])
    return extras


for ident in opt.actors or ["hana", "doyun", "isol", "jihu", "seorin", "hyeonu"]:
    for action in ["wave", "point"]:
        base = opt.root / ident / (action + ".mp4")
        met = opt.out / "metrics" / f"{ident}-{action}.json"
        dst = opt.out / f"{ident}-{action}-hand.json"
        if not base.exists() or not met.exists():
            continue
        raw = json.loads(met.read_text())
        times = []
        anchors = []
        for s in raw["samples"]:
            if "elbow" in s:
                times.append(s["f"])
                anchors.append([s[k] for k in ("wrist", "elbow", "index")])
        if not times:
            continue
        anchors = np.array(anchors)
        cap = cv2.VideoCapture(str(base))
        n = raw["frames"]
        items = []
        whole = []
        z = np.array(
            [np.interp(range(n), times, anchors[:, k, j]) for k in range(3) for j in range(2)]
        ).T.reshape(n, 3, 2)
        for i in range(n):
            ok, im = cap.read()
            if not ok:
                raise RuntimeError(base)
            extra = inspect_frame(im, z[i])
            items.append({"frame": i, "detached": extra})
        cap.release()
        dst.write_text(
            json.dumps({"source": raw["sha256"], "frames": items}, separators=(",", ":")) + "\n"
        )
        res = [(s["frame"], max([a[-2] for a in s["detached"]], default=0)) for s in items]
        res.sort(key=lambda a: -a[1])
        print(ident, action, ",".join(f"{f}={a}" for f, a in res[:8]))
