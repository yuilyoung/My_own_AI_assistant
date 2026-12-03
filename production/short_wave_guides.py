"""Infer a continuous wave between five photographs while keeping the palm registered."""

import argparse
import json
import tempfile
from pathlib import Path

import cv2
import numpy as np

from arm_guides import (
    GRID,
    H,
    W,
    XX,
    YY,
    aligned_frame,
    infer,
    interpolate_bones,
    matrix,
    read_arm_plate,
    smooth,
)
from author import read_plate

NAMES = ["body-front", "quarter-wave", "mid-wave", "upper-wave", "wave"]


def write_guides(root, actor, output, rife, model):
    folder = root / "registration" / actor
    base = read_plate(folder, "body-front")
    frames = [
        aligned_frame(base, read_arm_plate(folder, n, "wave"), n == "body-front")
        for n in NAMES
    ]
    target = output / actor / "wave"
    target.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for index in range(17):
            section = min(index // 4, 3)
            t = (index - section * 4) / 4
            a, b = frames[section : section + 2]
            if t == 0 or t == 1:
                cv2.imwrite(
                    str(target / f"{index:02d}.png"), a.image if t == 0 else b.image
                )
                continue
            pose = interpolate_bones(a.joints, b.joints, t)
            palm = 0.61 * pose[2] + 0.39 * pose[3]
            centered, rotated = [], []
            for src in [a, b]:
                hand = 0.61 * src.joints[2] + 0.39 * src.joints[3]
                shift = palm - hand
                translation = np.float32([[1, 0, shift[0]], [0, 1, shift[1]]])
                rot = matrix(src.joints[2], src.joints[3], pose[2], pose[3])
                for mat, values in [(translation, centered), (rot, rotated)]:
                    values.append(
                        cv2.warpAffine(
                            src.image,
                            mat,
                            (W, H),
                            flags=cv2.INTER_LINEAR,
                            borderMode=cv2.BORDER_REPLICATE,
                        )
                    )
            # A photographic cuff stays attached to the hand throughout the whole-image
            # transform; no sleeve is independently cut and pasted across a wrist seam.
            full = infer(rife, model, a.image, b.image, t, Path(tmp))
            tracked = infer(rife, model, *centered, t, Path(tmp))
            angular = infer(rife, model, *rotated, t, Path(tmp))
            reach = np.linalg.norm(pose[3] - pose[2])
            distal = smooth(
                (reach * 0.78 + 9 - np.linalg.norm(GRID - palm, axis=-1)) / 12
            )[..., None]
            tracked = angular * distal + tracked * (1 - distal)
            side = (
                smooth((pose[0, 0] + 8 - XX) / 20)
                * smooth((YY - pose[0, 1] + 87) / 30)
                * smooth((pose[0, 1] + 236 - YY) / 32)
            )
            out = np.clip(
                np.rint(tracked * side[..., None] + full * (1 - side[..., None])),
                0,
                255,
            ).astype("uint8")
            cv2.imwrite(str(target / f"{index:02d}.png"), out)
    (target / "candidate.json").write_text(
        json.dumps(
            {
                "photographs": NAMES,
                "subdivisions": 16,
                "registration": "RIFE v4.6 between five photographs, palm center and finger axis registered separately from the torso",
            },
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("work", type=Path)
    cli.add_argument("actor")
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--rife", type=Path, required=True)
    cli.add_argument("--model", type=Path, required=True)
    args = cli.parse_args()
    write_guides(args.work, args.actor, args.output, args.rife, args.model)
