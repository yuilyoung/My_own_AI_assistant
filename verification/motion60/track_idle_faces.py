"""Compare signed facial displacement in the six decoded resting-state films."""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

ACTORS = ("hana", "isol", "seorin", "doyun", "jihu", "hyeonu")
SAMPLE_FPS = 15


def stable_face_features(gray, face):
    mask = np.zeros(gray.shape, np.uint8)
    outline = cv2.convexHull(np.rint(face[:468]).astype(np.int32))
    cv2.fillConvexPoly(mask, outline, 255)
    mask = cv2.erode(mask, np.ones((3, 3), np.uint8))
    # Exclude the moving eyelids and mouth; these landmarks are from the
    # unanimated reference only. Subsequent locations are measured in pixels.
    for left, right, mid in ((33, 133, 159), (362, 263, 386), (61, 291, 13)):
        lo, hi = sorted([round(face[left, 0]) - 1, round(face[right, 0]) + 1])
        y = round(face[mid, 1])
        mask[y - 3 : y + 4, lo:hi] = 0
    return cv2.goodFeaturesToTrack(gray, 80, 0.006, 2.0, mask=mask, blockSize=3)


def displacement(video, registration):
    with np.load(registration) as data:
        face = data["face"]
    cap = cv2.VideoCapture(str(video))
    try:
        rate = cap.get(cv2.CAP_PROP_FPS)
        if rate not in (30.0, 60.0):
            raise ValueError(f"Unexpected cadence for {video} ({rate})")
        step = round(rate / SAMPLE_FPS)
        ok, neutral = cap.read()
        if not ok:
            raise ValueError(f"Missing first frame in {video}")
        gray = cv2.cvtColor(neutral, cv2.COLOR_BGR2GRAY)
        corners = stable_face_features(gray, face)
        if corners is None:
            raise ValueError(f"Missing neutral facial corners in {video}")
        positions = [[0.0, 0.0]]
        for frame in range(1, round(cap.get(cv2.CAP_PROP_FRAME_COUNT))):
            ok, image = cap.read()
            if not ok:
                raise ValueError(f"Could not decode frame {frame} of {video}")
            if frame % step:
                continue
            now = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            moved, valid, _ = cv2.calcOpticalFlowPyrLK(
                gray, now, corners, None, winSize=(17, 17), maxLevel=3
            )
            back, returned, _ = cv2.calcOpticalFlowPyrLK(
                now, gray, moved, None, winSize=(17, 17), maxLevel=3
            )
            error = np.linalg.norm((back - corners)[:, 0, :], axis=1)
            keep = (valid[:, 0] > 0) & (returned[:, 0] > 0) & (error < 0.65)
            if keep.sum() < 6:
                raise ValueError(f"Insufficient reciprocal matches in {video} frame {frame}")
            positions.append(np.median((moved - corners)[keep, 0, :], axis=0))
        return positions
    finally:
        cap.release()


def summarize(films, registration):
    trajectories = np.array(
        [
            displacement(films / actor / "idle.mp4", registration / actor / "body-front.npz")
            for actor in ACTORS
        ]
    )
    result = {}
    for axis, label in enumerate(("faceX", "faceY")):
        coordinates = trajectories[:, :, axis]
        pairs = np.corrcoef(coordinates)[np.tril_indices(len(ACTORS), -1)]
        result[label] = {
            "pairwiseMedian": round(float(np.median(pairs)), 3),
            "actorMotionRangePx": np.ptp(coordinates, axis=1).round(2).tolist(),
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "before", type=Path, help="Baseline video directory containing actor folders"
    )
    parser.add_argument("after", type=Path, help="New video directory containing actor folders")
    parser.add_argument("registration", type=Path, help="Restored registration directory")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    report = {
        "sampleFps": SAMPLE_FPS,
        "actors": list(ACTORS),
        "before": summarize(args.before, args.registration),
        "after": summarize(args.after, args.registration),
    }
    args.out.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
