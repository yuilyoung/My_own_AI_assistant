"""Measure local texture flicker on consecutive displayed frames of the shipped fixed-camera films.

Samples native triplets every 1/15 second. Compensates motion in each direction,
then compares the centre frame's band-pass luma to the two neighbouring exposures.
Masks track anatomical regions; skin, natural expression and occlusion changes also
contribute to the signal. Sharpness and motion are measured separately.
"""

import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

ACTORS = ("hana", "isol", "seorin", "doyun", "jihu", "hyeonu")
TAKES = ("idle", "bow", "nod", "tilt", "wave", "point", "greeting", "intro", "dialogue")
cv2.setNumThreads(1)


def top_center(frame, nose):
    x = round(float(nose))
    strip = frame[:180, x - 38 : x + 39].astype(np.int16)
    wall = frame[:180, :6].mean(axis=1, keepdims=True)
    mask = np.abs(strip - wall).mean(axis=2) > 22
    rows = np.flatnonzero(mask.sum(axis=1) >= 8)
    if not len(rows):
        raise ValueError("Head silhouette missing")
    y = int(rows[0])
    xs = np.nonzero(mask[y + 2 : y + 13])[1]
    return x + np.median(xs) - 38, y


def robust(values, q):
    return round(float(np.percentile(values, q)), 4) if len(values) else None


def measure_triplet(frames, rect, wall, flow_engine, hull=None):
    x0, y0, x1, y1 = np.rint(rect).astype(int)
    height, width = frames[1].shape[:2]
    pad = 8
    x, y = max(x0 - pad, 0), max(y0 - pad, 0)
    endx, endy = min(x1 + pad, width), min(y1 + pad, height)
    region = np.s_[y0 - y : y1 - y, x0 - x : x1 - x]
    ys, xs = np.mgrid[: endy - y, : endx - x].astype(np.float32)
    patches = [frame[y:endy, x:endx] for frame in frames]
    gray = [cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY) for patch in patches]
    detail = [
        im.astype(np.float32) - cv2.GaussianBlur(im.astype(np.float32), (0, 0), 1.25)
        for im in gray
    ]
    warped, speeds = [], []
    for i in (0, 2):
        uv = flow_engine.calc(gray[1], gray[i], None)
        warped.append(
            cv2.remap(detail[i], xs + uv[:, :, 0], ys + uv[:, :, 1], cv2.INTER_LINEAR)
        )
        speeds.append(np.linalg.norm(uv[region], axis=2))
    foreground = np.mean(abs(patches[1].astype(np.int16) - wall[y:endy]), axis=2) > 13
    mask = cv2.erode(foreground.astype(np.uint8), np.ones((3, 3), np.uint8))[region] > 0
    if hull is not None:
        inside = np.zeros(mask.shape, dtype=np.uint8)
        cv2.fillConvexPoly(inside, np.rint(hull - [x0, y0]).astype(np.int32), 1)
        mask &= inside > 0
    if mask.sum() < 40:
        raise ValueError(f"Anatomical region outside subject ({rect})")
    residual = np.abs(detail[1] - (warped[0] + warped[1]) / 2)[region]
    return [
        float(np.percentile(residual[mask], 95)),
        float(np.percentile(np.abs(detail[1][region][mask]), 90)),
        float(np.percentile(np.mean(speeds, axis=0)[mask], 90)),
    ]


def measure(path, face, joints, arm):
    cap = cv2.VideoCapture(str(path))
    rate = cap.get(cv2.CAP_PROP_FPS)
    count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if abs(rate - 60) > 0.01:
        raise ValueError(f"Unexpected fps for {path}")
    step = round(rate / 15)
    flow = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
    flow.setFinestScale(0)
    nose = face[1, 0]
    left, right = np.sort(face[[234, 454], 0])
    shoulder = joints[[11, 12]].mean(axis=0)
    breadth = abs(joints[11, 0] - joints[12, 0])
    torso = joints[[23, 24], 1].mean() - shoulder[1]
    face_box = np.array([left - 3, face[10, 1] - 8, right + 3, face[152, 1] - 1])
    coat_box = np.array(
        [
            shoulder[0] - 0.31 * breadth,
            shoulder[1] + 0.15 * torso,
            shoulder[0] + 0.31 * breadth,
            shoulder[1] + 0.60 * torso,
        ]
    )
    data = {"head": [], "garment": []}
    if arm:
        data["hand_cuff"] = []
    bg = []
    recent = []
    top_y = []
    boundaries = {}
    for i in range(count):
        ok, frame = cap.read()
        if not ok:
            raise ValueError(f"Truncated {path}, frame {i}")
        if i == 0:
            neutral = np.array(top_center(frame, nose))
        recent.append(frame)
        if len(recent) > 3:
            recent.pop(0)
        if i in (1, count - 1):
            x0, y0, x1, y1 = np.rint(face_box).astype(int)
            region = np.s_[y0:y1, x0:x1]
            diff = np.abs(recent[-1][region].astype(np.int16) - recent[-2][region])
            boundaries["first_pair" if i == 1 else "last_pair"] = {
                "mean_rgb_difference": round(float(diff.mean()), 4),
                "p95_rgb_difference": robust(diff, 95),
            }
        if i < 2 or (i - 2) % step:
            continue
        middle = recent[1]
        dx, dy = np.array(top_center(middle, nose)) - neutral
        top_y.append(dy)
        wall = middle[:, :6].mean(axis=1, keepdims=True).astype(np.int16)
        data["head"].append(
            measure_triplet(recent, face_box + [dx, dy, dx, dy], wall, flow)
        )
        data["garment"].append(
            measure_triplet(recent, coat_box + [0, 0.40 * dy, 0, 0.40 * dy], wall, flow)
        )
        if arm:
            pose = arm[i - 1]
            hand = np.asarray(pose["hand_points"])[:, :2]
            wrist, elbow = hand[0], np.asarray(pose["elbow"])[:2]
            direction = elbow - wrist
            direction /= max(0.01, np.linalg.norm(direction))
            normal = np.array([-direction[1], direction[0]]) * 5
            cuff = wrist + 14 * direction
            outline = np.vstack((hand, cuff - normal, cuff + normal))
            hull = cv2.convexHull(outline.astype(np.float32))[:, 0]
            rect = np.r_[np.floor(hull.min(axis=0)) - 2, np.ceil(hull.max(axis=0)) + 3]
            data["hand_cuff"].append(measure_triplet(recent, rect, wall, flow, hull))
        # This edge strip is safely outside all six actor silhouettes.
        a, b, c = [f[10:450, 0:10].astype(np.float32) for f in recent]
        bg.append(float(np.percentile(np.abs(b - (a + c) / 2), 95)))
    cap.release()
    result = {}
    for name, values in data.items():
        residual, detail, speed = np.asarray(values).T
        result[name] = {
            "median_triplet_p95": robust(residual, 50),
            "p90_triplet_p95": robust(residual, 90),
            "median_detail_p90": robust(detail, 50),
            "p90_speed_px_per_frame": robust(speed, 90),
            "worst_triplet_frame": int(np.argmax(residual) * step + 1),
        }
    return {
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "frames": count,
        "sampled_triplets": len(bg),
        "background_p90_triplet_p95": robust(bg, 90),
        "head_top_range_px": int(np.ptp(top_y)),
        "neutral_face": boundaries,
        **result,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "video", type=Path, help="Directory containing per-actor MP4 folders"
    )
    parser.add_argument(
        "registration", type=Path, help="Restored registration directory"
    )
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--arm-evidence", type=Path, help="Per-frame hand tracks for this exact release"
    )
    parser.add_argument("--actors", nargs="+", default=ACTORS)
    parser.add_argument("--takes", nargs="+", default=TAKES)
    args = parser.parse_args()
    measures = {}
    for actor in args.actors:
        with np.load(args.registration / actor / "body-front.npz") as source:
            face, joints = source["face"], source["joints"]
        for take in args.takes:
            key = f"{actor}/{take}"
            path = args.video / actor / f"{take}.mp4"
            arm = None
            if args.arm_evidence and take in ("point", "wave"):
                track = json.loads(
                    (args.arm_evidence / actor / (take + ".json")).read_text()
                )
                if (
                    track["video_sha256"]
                    != hashlib.sha256(path.read_bytes()).hexdigest()
                ):
                    raise ValueError(f"Mismatched hand track for {key}")
                arm = track["joints"]
            measures[key] = measure(path, face, joints, arm)
            clip = measures[key]
            print(
                key,
                clip["head"]["p90_triplet_p95"],
                clip["garment"]["p90_triplet_p95"],
                flush=True,
            )
        args.out.write_text(json.dumps(measures, indent=2) + "\n")


if __name__ == "__main__":
    main()
