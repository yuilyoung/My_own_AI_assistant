"""Matte a neutral sleeve and hand from the actor's own studio photograph with MobileSAM."""

import argparse
from pathlib import Path

import cv2
import numpy as np
import torch
from mobile_sam import SamPredictor, sam_model_registry


def unit(v):
    return v / max(np.linalg.norm(v), 1e-6)


def distance_to_segment(grid, start, end):
    v = end - start
    t = np.clip(((grid - start) @ v) / np.dot(v, v), 0, 1)
    return np.linalg.norm(grid - (start + t[..., None] * v), axis=-1)


def measure(predictor, photograph, output, markup=None):
    data = np.load(photograph)
    img, joints = data["image"], data["joints"]
    shoulder, elbow, wrist = joints[[12, 14, 16]]
    span = np.linalg.norm(joints[11] - shoulder)
    palm = (joints[18] + joints[20]) / 2
    tip = wrist + unit(palm - wrist) * span * 0.46
    # Sleeve edge against the torso is continuous in this frontal A-pose. Tell
    # the segmenter which side of the armpit belongs to the selected arm.
    positive = [
        shoulder + [-3, 3],
        (shoulder + elbow) / 2,
        elbow,
        (elbow + wrist) / 2,
        wrist + 0.16 * (elbow - wrist),
        0.5 * (wrist + palm),
        palm,
    ]
    negative = [
        shoulder + [0.32 * span, 0.23 * span],
        elbow + [0.49 * span, 0],
        wrist + [0.52 * span, 0],
        wrist + [-0.49 * span, 0.2 * span],
        shoulder + [0, -0.55 * span],
    ]
    bbox = [
        min(shoulder[0], wrist[0], tip[0]) - 0.38 * span,
        shoulder[1] - 0.23 * span,
        shoulder[0] + 0.31 * span,
        tip[1] + 0.15 * span,
    ]
    predictor.set_image(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    coords = np.float32(positive + negative)
    labels = np.r_[np.ones(len(positive), "int32"), np.zeros(len(negative), "int32")]
    masks, scores, _ = predictor.predict(
        point_coords=coords,
        point_labels=labels,
        box=np.float32(bbox),
        multimask_output=True,
    )
    grid = np.stack(np.meshgrid(np.arange(img.shape[1]), np.arange(img.shape[0])), -1)
    d1 = distance_to_segment(grid, shoulder, elbow)
    d2 = distance_to_segment(grid, elbow, wrist)
    d3 = distance_to_segment(grid, wrist, tip)
    probable = (d1 < span * 0.18) | (d2 < span * 0.14) | (d3 < span * 0.13)
    allowed = (d1 < span * 0.32) | (d2 < span * 0.25) | (d3 < span * 0.24)
    best = max(
        range(len(masks)),
        key=lambda k: np.sum(masks[k] & probable) / np.sum(masks[k] | probable) + 0.12 * scores[k],
    )
    mask = np.uint8(255 * (masks[best] & allowed))
    # SAM may return the sleeve up to the cuff; also erase the original bare
    # hand below it when constructing the clean, arm-free body underneath.
    arm_axis = unit(palm - wrist)
    below = (grid - wrist) @ arm_axis
    ext = (d3 < span * 0.19) & (below > -3) & (data["alpha"] > 96)
    skin = cv2.cvtColor(img, cv2.COLOR_BGR2YCrCb)
    ext &= (skin[:, :, 1] > 132) & (skin[:, :, 2] < 132)
    mask[ext] = 255
    # Fill tiny enclosed false-negative holes in opaque cloth.
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if contours:
        cv2.drawContours(mask, [max(contours, key=cv2.contourArea)], -1, 255, -1)
    output.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(output), mask)
    print(output, round(float(scores[best]), 3), int((mask > 127).sum()), flush=True)
    if markup:
        viz = img.copy()
        viz[:, :, 1] = np.where(mask > 0, np.minimum(255, 0.45 * img[:, :, 1] + 142), img[:, :, 1])
        cv2.imwrite(str(markup), viz)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("actors", nargs="+")
    args = parser.parse_args()
    torch.set_num_threads(3)
    model = sam_model_registry["vit_t"](checkpoint=str(args.checkpoint)).eval()
    predictor = SamPredictor(model)
    with torch.inference_mode():
        for actor in args.actors:
            folder = args.root / "arm-sources" / actor
            folder.mkdir(parents=True, exist_ok=True)
            measure(
                predictor,
                args.root / "registration" / actor / "body-front.npz",
                folder / "arm-matte.png",
                folder / "arm-overlay.jpg",
            )
