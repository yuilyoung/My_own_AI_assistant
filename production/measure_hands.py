"""Measure 21 landmarks in each source hand, retaining the actual wrist pivot."""

import argparse
import hashlib
import json
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np


def measure(detector, data, *, with_depth=False):
    image = data["original"]
    j = data["joints"]
    span = np.linalg.norm(j[11] - j[12])
    c = 0.55 * j[16] + 0.45 * j[20]
    candidates = []
    for m in (0.68, 0.85, 0.53, 1.07):
        r = round(span * m)
        x0, y0 = np.maximum([0, 0], np.floor(c - r)).astype(int)
        x1, y1 = np.minimum([image.shape[1], image.shape[0]], np.ceil(c + r)).astype(int)
        crop = cv2.resize(image[y0:y1, x0:x1], (384, 384), interpolation=cv2.INTER_CUBIC)
        for turns in (0, 1, 3, 2):
            inp = np.ascontiguousarray(np.rot90(crop, turns))
            det = detector.process(cv2.cvtColor(inp, cv2.COLOR_BGR2RGB))
            if not det.multi_hand_landmarks:
                continue
            for hand in det.multi_hand_landmarks:
                pts = np.array([[p.x, p.y] for p in hand.landmark])
                for _ in range(turns):
                    pts = np.column_stack([1 - pts[:, 1], pts[:, 0]])
                pts = pts * [x1 - x0, y1 - y0] + [x0, y0]
                err = np.linalg.norm(pts[0] - j[16])
                if err < span * 0.30:
                    depth = (x1 - x0) * np.asarray([p.z for p in hand.landmark])
                    candidates.append(
                        (
                            err,
                            np.column_stack([pts, depth - depth[0]]) if with_depth else pts,
                        )
                    )
            if candidates and candidates[-1][0] < span * 0.16:
                break
        if candidates:
            break
    if not candidates:
        raise RuntimeError("Could not measure active hand; inspect that source photograph")
    return min(candidates, key=lambda p: p[0])[1]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("actors", nargs="+")
    parser.add_argument(
        "--depth-only",
        action="store_true",
        help="save wrist-relative depths beside the sleeve observations",
    )
    args = parser.parse_args()
    with mp.solutions.hands.Hands(
        static_image_mode=True,
        model_complexity=1,
        max_num_hands=2,
        min_detection_confidence=0.26,
    ) as detector:
        for actor in args.actors:
            dest = args.root / "arm-sources" / actor
            dest.mkdir(parents=True, exist_ok=True)
            for name in (
                "body-front",
                "quarter-wave",
                "mid-wave",
                "upper-wave",
                "wave",
                "quarter-point",
                "mid-point",
                "upper-point",
                "point",
            ):
                path = args.root / "registration" / actor / (name + ".npz")
                if not path.exists():
                    continue
                data = np.load(path)
                pts = measure(detector, data, with_depth=args.depth_only)
                if args.depth_only:
                    stored = json.loads((dest / (name + "-hand.json")).read_text())
                    # Previous photo observations and the depth estimate must
                    # describe the same hand and the same cropped camera view.
                    residual = float(np.linalg.norm(pts[:, :2] - stored["points"], axis=1).max())
                    if residual > 1.0:
                        raise ValueError(
                            f"Different hand observation at {actor}/{name}: {residual:.2f}px"
                        )
                    depth_path = (
                        Path(__file__).with_name("arm-plates") / actor / (name + "-depth.json")
                    )
                    depth_path.parent.mkdir(parents=True, exist_ok=True)
                    depth_path.write_text(
                        json.dumps(
                            {
                                "source_sha256": stored["source_sha256"],
                                "depth": pts[:, 2].round(5).tolist(),
                            }
                        )
                        + "\n"
                    )
                    continue
                result = {
                    "source": name,
                    "points": pts.round(4).tolist(),
                    "source_sha256": hashlib.sha256(
                        (args.root / "refs" / actor / (name + ".png")).read_bytes()
                    ).hexdigest(),
                }
                (dest / (name + "-hand.json")).write_text(json.dumps(result, indent=2) + "\n")
                print(
                    actor,
                    name,
                    "wrist",
                    pts[0].round(1),
                    "index",
                    pts[8].round(1),
                    flush=True,
                )
