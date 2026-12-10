"""Extract the actor's raised sleeve from the registered cloth exposures with MobileSAM."""

import argparse
import itertools
import json
from pathlib import Path

import cv2
import numpy as np
import torch
from mobile_sam import SamPredictor, sam_model_registry
from prepare_arm_mattes import distance_to_segment


def sleeve(predictor, reg, hand):
    image = reg["image"]
    shoulder, elbow = reg["joints"][[12, 14]]
    wrist = hand[0]
    span = np.linalg.norm(reg["joints"][11] - shoulder)
    chain = np.array([shoulder, elbow, wrist])
    internal = [
        (1 - t) * a + t * b for a, b in itertools.pairwise(chain) for t in (0.25, 0.50, 0.75)
    ]
    chest = (reg["joints"][11] + shoulder) / 2
    excludes = [chest + [0, v * span] for v in (0.2, 0.75, 1.25)]
    excludes += [shoulder - [0, 0.36 * span], hand[9], hand[12]]
    box = np.r_[
        chain.min(0) - span * np.array([0.26, 0.16]),
        chain.max(0) + span * np.array([0.24, 0.18]),
    ]
    predictor.set_image(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
    masks, scores, _ = predictor.predict(
        point_coords=np.float32(internal + excludes),
        point_labels=np.int32([1] * len(internal) + [0] * len(excludes)),
        box=np.float32(box),
        multimask_output=True,
    )
    y, x = np.mgrid[: image.shape[0], : image.shape[1]]
    grid = np.dstack([x, y])
    up = distance_to_segment(grid, shoulder, elbow)
    fore = distance_to_segment(grid, elbow, wrist)
    inner = (up < span * 0.13) | (fore < span * 0.10)
    allowed = (up < span * 0.30) | (fore < span * 0.23)
    best = max(
        range(len(masks)),
        key=lambda k: np.sum(inner & masks[k]) / np.sum(inner | masks[k]) + 0.12 * scores[k],
    )
    # The camera silhouette is authoritative on the wall side; the cloth
    # segmentation prevents the adjacent torso/hand from becoming sleeve UVs.
    return np.uint8(255 * (masks[best] & allowed & (reg["alpha"] > 80)))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("checkpoint", type=Path)
    p.add_argument("actors", nargs="+")
    args = p.parse_args()
    torch.set_num_threads(2)
    predictor = SamPredictor(sam_model_registry["vit_t"](checkpoint=str(args.checkpoint)).eval())
    with torch.inference_mode():
        for actor in args.actors:
            out = Path(__file__).resolve().parent / "arm-plates" / actor
            out.mkdir(parents=True, exist_ok=True)
            for points in sorted((args.work / "arm-sources" / actor).glob("*-hand.json")):
                name = points.name.removesuffix("-hand.json")
                if name == "body-front":
                    continue
                with np.load(args.work / "registration" / actor / (name + ".npz")) as reg:
                    mask = sleeve(
                        predictor,
                        reg,
                        np.array(json.loads(points.read_text())["points"]),
                    )
                if not cv2.imwrite(str(out / (name + ".png")), mask):
                    raise OSError(f"Could not save {actor}/{name}")
                print(actor, name, int(np.count_nonzero(mask)), flush=True)


if __name__ == "__main__":
    main()
