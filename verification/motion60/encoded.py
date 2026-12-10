"""Measure decoded luma differences in matched native frames and movement timing at 30 Hz."""

import argparse
import hashlib
import itertools
import json
from pathlib import Path

import cv2
import numpy as np

ACTORS = ("hana", "isol", "seorin", "doyun", "jihu", "hyeonu")
ACTIONS = (
    "idle",
    "bow",
    "wave",
    "point",
    "tilt",
    "nod",
    "greeting",
    "intro",
    "dialogue",
)
cv2.setNumThreads(1)


def read_movie(path):
    cap = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
    fps = cap.get(cv2.CAP_PROP_FPS)
    frames = []
    while True:
        ok, img = cap.read()
        if not ok:
            break
        y = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        frames.append(y)
    cap.release()
    assert frames and fps > 0, path
    return np.asarray(frames), fps


def measure(path):
    frames, fps = read_movie(path)
    count, h, w = frames.shape
    # Compare on the same 30 Hz clock even for material authored at 60 Hz.
    f30 = frames[:: round(fps / 30)]
    # Foreground bounding area excludes most background. Raw luma distances intentionally
    # include cloth and face texture instead of reconstructing joint positions.
    roi = f30[:, int(0.04 * h) : int(0.78 * h), int(0.15 * w) : int(0.85 * w)]
    delta = np.abs(np.diff(roi.astype(np.int16), axis=0)).mean(axis=(1, 2))
    excursion = np.abs(roi.astype(np.int16) - roi[:1].astype(np.int16)).mean(
        axis=(1, 2)
    )
    curve = np.convolve(excursion, [0.25, 0.5, 0.25], "same")
    first_peak = int(np.argmax(curve))
    half = np.flatnonzero(curve >= 0.5 * curve.max())

    # Count differing pixels: a 10-code change in at least 0.1 percent of the frame.
    def motion(a, b):
        diff = cv2.absdiff(a, b)
        return (diff > 10).sum() / (h * w)

    active = np.array([motion(a, b) for a, b in itertools.pairwise(f30)]) >= 0.001
    intermediate = []
    if abs(fps - 60) < 0.001:
        for i, act in enumerate(active[: (len(frames) - 1) // 2]):
            if act:
                k = 2 * i
                intermediate.append(
                    min(
                        motion(frames[k], frames[k + 1]),
                        motion(frames[k + 1], frames[k + 2]),
                    )
                )
    return {
        "fps": fps,
        "frames": count,
        "dimensions": [w, h],
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "peak_s": round(first_peak / 30, 3),
        "half_rise_s": round(half[0] / 30, 3),
        "half_fall_s": round(half[-1] / 30, 3),
        "neutral_join_mad": round(float(cv2.absdiff(frames[0], frames[-1]).mean()), 4),
        "p95_step_mad_30hz": round(float(np.quantile(delta, 0.95)), 4),
        "active_intervals": int(active.sum()),
        "visible_midpoints": int(sum(v >= 0.001 for v in intermediate)),
        "midpoint_tests": len(intermediate),
        "activity_curve_30hz": delta.round(4).tolist(),
    }


ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("root", type=Path)
ap.add_argument("output", type=Path)
ap.add_argument("--actors", nargs="*", default=ACTORS)
ap.add_argument("--actions", nargs="*", default=ACTIONS)
args = ap.parse_args()
out = {}
for actor in args.actors:
    out[actor] = {}
    for action in args.actions:
        row = measure(args.root / actor / (action + ".mp4"))
        out[actor][action] = row
    print(
        actor,
        [
            (k, v["peak_s"], v["half_rise_s"], v["half_fall_s"])
            for k, v in out[actor].items()
        ],
        flush=True,
    )
    args.output.write_text(json.dumps(out, indent=2) + "\n")
