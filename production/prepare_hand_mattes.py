"""Isolate each photographed hand using its 21 measured landmarks and MobileSAM."""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
import torch
from mobile_sam import SamPredictor, sam_model_registry


def matte(predictor, root, actor, action):
    folder = root / "arm-sources" / actor
    coords = folder / (action + "-hand.json")
    if not coords.exists():
        return
    pts = np.float32(json.loads(coords.read_text())["points"])
    image = np.load(root / "registration" / actor / (action + ".npz"))["original"]
    width = np.linalg.norm(pts[5] - pts[17])
    lo = np.maximum(np.floor(pts.min(0) - max(10, width * 0.54)), 0).astype(int)
    hi = np.minimum(np.ceil(pts.max(0) + max(10, width * 0.54)), [384, 640]).astype(int)
    # Crop before encoding so each individual digit occupies enough pixels in
    # MobileSAM's image encoder; leave room to identify the real wrist seam.
    x0, y0 = lo
    x1, y1 = hi
    crop = image[y0:y1, x0:x1]
    s = 384 / max(crop.shape[:2])
    cv = crop if s == 1 else cv2.resize(crop, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
    ll = (pts - lo) * s
    p0, pk = ll[0], ll[[5, 9, 13, 17]].mean(0)
    fore = (p0 - pk) / max(1, np.linalg.norm(p0 - pk))
    positive = np.vstack([pk, ll[[1, 5, 9, 13, 17, 3, 7, 11, 15, 19]]])
    negatives = [p0 + fore * width * s * 0.62]
    predictor.set_image(cv2.cvtColor(cv, cv2.COLOR_BGR2RGB))
    masks, scores, _ = predictor.predict(
        point_coords=np.vstack([positive, negatives]),
        point_labels=np.r_[np.ones(len(positive), int), [0]],
        box=np.r_[ll.min(0) - 0.22 * width * s, ll.max(0) + 0.22 * width * s],
        multimask_output=True,
    )
    grid = np.stack(np.meshgrid(np.arange(cv.shape[1]), np.arange(cv.shape[0])), axis=-1)
    hand_region = (grid - p0) @ fore < width * s * 0.21
    best = max(
        range(len(masks)),
        key=lambda k: scores[k] - 0.8 * np.mean(masks[k] & ~hand_region),
    )
    mask = masks[best].astype("uint8") * 255
    mask[~hand_region] = 0
    comps, lab, stats, _ = cv2.connectedComponentsWithStats(mask)
    if comps > 1:
        mask = np.uint8((lab == np.argmax(stats[1:, cv2.CC_STAT_AREA]) + 1) * 255)
    matte = np.zeros(image.shape[:2], np.uint8)
    matte[y0:y1, x0:x1] = cv2.resize(mask, (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA)
    cv2.imwrite(str(folder / (action + "-hand-matte.png")), matte)
    print(
        actor,
        action,
        round(float(scores[best]), 3),
        round(matte.sum() / 255),
        flush=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("weights", type=Path)
    p.add_argument("actors", nargs="+")
    a = p.parse_args()
    torch.set_num_threads(3)
    pred = SamPredictor(sam_model_registry["vit_t"](checkpoint=str(a.weights)).eval())
    with torch.inference_mode():
        for actor in a.actors:
            for action in (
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
                matte(pred, a.root, actor, action)
