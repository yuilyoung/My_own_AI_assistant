"""Measure the continuity of a photographed gesture before publishing its key bank."""

import argparse, json
from pathlib import Path
import cv2
import numpy as np
import mediapipe as mp
from arm_guides import aligned_frame, interpolate_bones, read_arm_plate
from author import read_plate, clean_back


def verify(root, actor, act, dest):
    reg = root / "registration" / actor
    base = read_plate(reg, "body-front")
    names = json.loads((dest / "candidate.json").read_text())["photographs"]
    frames = [
        aligned_frame(base, read_arm_plate(reg, name, act), name == "body-front")
        for name in names
    ]
    bg = clean_back(base).astype(float)
    data = []
    with mp.solutions.pose.Pose(
        static_image_mode=True, model_complexity=1, min_detection_confidence=0.35
    ) as detector:
        for idx in range(17):
            pos = idx * (len(names) - 1) / 16
            seg = min(int(pos), len(frames) - 2)
            t = pos - seg
            j = interpolate_bones(frames[seg].joints, frames[seg + 1].joints, t)
            im = cv2.imread(str(dest / f"{idx:02d}.png"))
            obs = detector.process(cv2.cvtColor(im, cv2.COLOR_BGR2RGB))
            if not obs.pose_landmarks:
                raise RuntimeError(f"lost body {actor} {act} {idx}")
            observed = np.array(
                [
                    [p.x * im.shape[1], p.y * im.shape[0]]
                    for p in obs.pose_landmarks.landmark
                ]
            )
            delta = float(np.linalg.norm(observed[16] - j[2]))
            foreground = (np.linalg.norm(im.astype(float) - bg, axis=2) > 14).astype(
                np.uint8
            )
            filled = cv2.morphologyEx(
                foreground,
                cv2.MORPH_CLOSE,
                cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)),
            )
            # Probe the skin and cloth between the estimated elbow and wrist.
            occupancy = []
            for u in np.linspace(0.05, 0.95, 9):
                x, y = np.rint(j[1] * (1 - u) + j[2] * u).astype(int)
                occupancy.append(float(filled[y - 4 : y + 5, x - 4 : x + 5].mean()))
            _, labels = cv2.connectedComponents(filled)
            sx, sy = np.rint(j[0]).astype(int)
            wx, wy = np.rint(j[2]).astype(int)
            common = (
                set(labels[sy - 7 : sy + 8, sx - 7 : sx + 8].ravel())
                & set(labels[wy - 6 : wy + 7, wx - 6 : wx + 7].ravel())
            ) - {0}
            data.append(
                dict(
                    frame=idx,
                    wrist_pose_error_px=round(delta, 1),
                    forearm_median_coverage=round(float(np.median(occupancy)), 3),
                    wrist_connected=bool(common),
                )
            )
    summary = {
        "actor": actor,
        "action": act,
        "frames": 17,
        "photographs": names,
        "min_forearm_median_coverage": min(x["forearm_median_coverage"] for x in data),
        "min_wrist_connected": all(x["wrist_connected"] for x in data),
        "max_wrist_pose_error_px": max(x["wrist_pose_error_px"] for x in data),
        "frames_checked": data,
    }
    (dest / "arm-qa.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(
        actor,
        act,
        {
            k: v
            for k, v in summary.items()
            if k not in ["frames_checked", "photographs"]
        },
        flush=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("work", type=Path)
    p.add_argument("actor")
    p.add_argument("action")
    p.add_argument("output", type=Path)
    args = p.parse_args()
    verify(args.work, args.actor, args.action, args.output)
