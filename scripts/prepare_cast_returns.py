"""Index visually matched return poses in the released silent actions.

The player may seek to these existing frames before switching between two shots.
Run with OpenCV and NumPy whenever the source MP4s change.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

WEB = Path(__file__).resolve().parents[1] / "apps/web/src"
ACTORS = ("hana", "isol", "seorin", "doyun", "jihu", "hyeonu")
ACTIONS = ("bow", "wave", "point", "tilt", "nod")
# Keep the same wall-clock budget regardless of the shot’s native frame rate.
MAX_RETURN_SECONDS = 22 / 30


def analyze(path):
    import cv2

    capture = cv2.VideoCapture(str(path))
    frames = []
    try:
        fps = capture.get(cv2.CAP_PROP_FPS)
        if not np.isfinite(fps) or fps <= 0:
            raise ValueError(f"{path}: missing frame rate")
        max_return = max(1, round(fps * MAX_RETURN_SECONDS))
        while True:
            ok, image = capture.read()
            if not ok:
                break
            small = cv2.resize(image, (72, 120), interpolation=cv2.INTER_AREA)
            frames.append(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32))
    finally:
        capture.release()
    frames = np.stack(frames)
    # Compare only visibly moving pixels. A matching backdrop must not conceal a different pose.
    moving = np.ptp(frames, axis=0) > 8
    if not np.any(moving):
        raise ValueError(f"{path}: no visible movement")
    values = frames[:, moving]
    neutral = np.abs(values - values[-1]).mean(axis=1)
    peak = int(np.argmax(neutral))
    # The absolute upper bound excludes only a visually neutral, redundant tail.
    tolerance = max(1.0, min(2.5, neutral[peak] * 0.05))
    clear = np.flatnonzero(neutral > tolerance)
    end = min(len(frames) - 1, int(clear[-1]) + 1) if len(clear) else peak
    # A filmed return can include a second clothing/weight adjustment after
    # the bow itself. Choose an actual end for each interruption point; forcing
    # every return to finish at one absolute frame can exclude the deepest bow.
    terminal = np.zeros(end, dtype=int)
    for start in range(peak, end):
        window = neutral[start + 1 : min(start + max_return, end) + 1]
        best = float(window.min())
        # Avoid holding a near-identical pose to save a tiny amount of noise.
        terminal[start] = start + 1 + int(np.flatnonzero(window <= best + 0.25)[0])
    # Use a short, time-based displacement vector: two similar silhouettes can
    # have completely different directions of travel (especially on a wave).
    stride = max(1, round(fps * 0.05))
    indices = np.arange(len(values))
    incoming = values - values[np.maximum(0, indices - stride)]
    outgoing = values[np.minimum(len(values) - 1, indices + stride)] - values
    match = []
    stop = []
    for i, pose in enumerate(values):
        lo = max(peak, i)
        chosen, until = -1, -1
        if lo < end and neutral[i] >= 3.5:
            starts = np.arange(lo, end)
            exits = terminal[lo:end]
            jump = np.abs(values[lo:end] - pose).mean(axis=1)
            remaining = neutral[exits]
            allowed = (jump <= min(12, neutral[i] * 0.52)) & (
                remaining <= min(18, neutral[i] * 0.50)
            )
            if np.any(allowed):
                direction = np.abs(outgoing[starts] - incoming[i]).mean(axis=1)
                # Keep moving forward through contiguous footage when pose and
                # speed agree. Penalize an abrupt turn and a non-neutral exit.
                cost = jump + 0.45 * direction + 1.2 * remaining + 0.6 * (exits - starts) / fps
                candidate = int(np.argmin(np.where(allowed, cost, np.inf)))
                chosen, until = int(starts[candidate]), int(exits[candidate])
        match.append(chosen)
        stop.append(until)
    return {
        "fps": fps,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "end": end,
        "match": match,
        "stop": stop,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--check", action="store_true", help="verify the index belongs to the shipped takes"
    )
    p.add_argument("--web", type=Path, default=WEB, help="app src containing cast-video")
    p.add_argument("--out", type=Path, help="defaults to WEB/cast-returns.json")
    args = p.parse_args()
    output = args.out or args.web / "cast-returns.json"
    result = json.loads(output.read_text()) if args.check else {}
    for actor in ACTORS:
        if not args.check:
            result[actor] = {}
        for action in ACTIONS:
            path = args.web / "cast-video" / actor / f"{action}.mp4"
            if args.check:
                if result[actor][action]["sha256"] != hashlib.sha256(path.read_bytes()).hexdigest():
                    raise ValueError(f"{path}: regenerate the return poses")
            else:
                result[actor][action] = analyze(path)
    if not args.check:
        output.write_text(json.dumps(result, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
