"""Foot-register genuine photographic gesture poses without changing the upper anatomy."""

import argparse
import json
import subprocess
from pathlib import Path

import cv2
import numpy as np
from author import H, W, clean_back, blur_alpha, read_plate

cv2.setNumThreads(1)


def register_to_floor(base, plate):
    background = clean_back(base)
    orig = base["image"]
    p = plate["joints"]
    q = base["joints"]
    hip0 = p[[23, 24]].mean(0)
    hip = q[[23, 24]].mean(0)
    foot0 = p[[27, 28]].mean(0)
    foot = q[[27, 28]].mean(0)
    scale = np.clip((foot[1] - hip[1]) / (foot0[1] - hip0[1]), 0.82, 1.36)
    shoulder_scale = abs((q[11, 0] - q[12, 0]) / (p[11, 0] - p[12, 0]))
    # One photographic plate has shortened lower legs in projection. Estimate
    # upper-body scale independently when shoulder and ankle measurements differ
    # substantially; otherwise a planted ankle would inflate the bowed face.
    upper_scale = shoulder_scale if abs(scale / shoulder_scale - 1) > 0.20 else scale
    # Register the pelvis and scale uniformly down to each planted ankle. Face,
    # torso and hand geometry all retain the photographic camera's projection.
    yy, xx = np.mgrid[0:H, 0:W].astype("float32")
    sy = hip0[1] + (yy - hip[1]) / np.where(yy < hip[1], upper_scale, scale)
    sx = hip0[0] + (xx - hip[0]) / upper_scale
    legs = np.argsort(q[[27, 28], 0])
    pfeet = p[[27, 28]][legs]
    qfeet = q[[27, 28]][legs]
    side = np.clip((xx - qfeet[0, 0]) / max(10, qfeet[1, 0] - qfeet[0, 0]), 0, 1)
    left = pfeet[0, 0] - (hip0[0] + (qfeet[0, 0] - hip[0]) / upper_scale)
    right = pfeet[1, 0] - (hip0[0] + (qfeet[1, 0] - hip[0]) / upper_scale)
    t = np.clip((yy - hip[1]) / (foot[1] - hip[1] - 50), 0, 1)
    t = t * t * (3 - 2 * t)
    sx += t * ((1 - side) * left + side * right)
    coords = np.stack([sx, sy], axis=-1).astype(np.float32)
    fg = cv2.remap(
        plate["image"], coords, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE
    )
    a = cv2.remap(
        blur_alpha(plate["alpha"]),
        coords,
        None,
        cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
    )[:, :, None]
    ratio = np.clip((yy - (foot[1] - 105)) / 62, 0, 1)
    ratio = ratio * ratio * (3 - 2 * ratio)
    ratio = ratio[:, :, None]
    # Blend only foreground colours. Morph the trouser silhouettes with signed
    # distances so a gap between legs never contains two translucent cloth edges.
    a0 = blur_alpha(base["alpha"])[:, :, None]

    def signed_distance(matte):
        mask = (matte[:, :, 0] > 0.5).astype("uint8")
        return (
            cv2.distanceTransform(mask, cv2.DIST_L2, 3)
            - cv2.distanceTransform(1 - mask, cv2.DIST_L2, 3)
        )[:, :, None]

    solid = np.clip(
        0.5 + ((1 - ratio) * signed_distance(a) + ratio * signed_distance(a0)) * 0.7,
        0,
        1,
    )
    weight = a * (1 - ratio) + a0 * ratio
    cloth = (fg * a * (1 - ratio) + orig * a0 * ratio) / np.maximum(weight, 0.001)
    comp = cloth * solid + background * (1 - solid)
    comp = np.where(ratio == 1, orig, comp)
    return np.clip(np.rint(comp), 0, 255).astype("uint8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("actor")
    parser.add_argument("actions", nargs="+", choices=("bow",))
    parser.add_argument("--rife", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    args = parser.parse_args()
    reg = args.work / "registration" / args.actor
    base = read_plate(reg, "body-front")
    for action in args.actions:
        targets = ("body-front", "mid-bow", "bow")
        dest = args.work / "registered-poses" / args.actor / action
        dest.mkdir(exist_ok=True, parents=True)
        photos = []
        for target in targets:
            image = (
                base["image"]
                if target == "body-front"
                else register_to_floor(base, read_plate(reg, target))
            )
            photos.append((target, image))
        # Infer actual image motion between TWO photographs of successive poses.
        # Refine short sections hierarchically: predicted midpoints become the
        # two nearer photographs for the next model call, reducing displacement.
        count = 16
        for i, (name, im) in enumerate(photos):
            mark = round(i * count / (len(photos) - 1))
            cv2.imwrite(str(dest / f"{mark:02d}.png"), im)
        interval = count // (len(photos) - 1)
        while interval >= 2:
            for left in range(0, count, interval):
                right = left + interval
                mid = left + interval // 2
                out = dest / f"{mid:02d}.png"
                subprocess.run(
                    [
                        str(args.rife),
                        "-0",
                        str(dest / f"{left:02d}.png"),
                        "-1",
                        str(dest / f"{right:02d}.png"),
                        "-o",
                        str(out),
                        "-s",
                        ".5",
                        "-m",
                        str(args.model),
                        "-g",
                        "-1",
                        "-j",
                        "1:1:1",
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                if not out.is_file():
                    raise OSError(out)
            interval //= 2
        (dest / "source.json").write_text(
            json.dumps(
                {"photographs": [p[0] for p in photos], "subdivisions": count}, indent=2
            )
            + "\n"
        )
        print(args.actor, action, [p[0] for p in photos], flush=True)


if __name__ == "__main__":
    main()
