"""Compare the published live photos, studio posters and actual encoded take openings to the final registered photographic master."""

import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("stage", type=Path)
p.add_argument("app", type=Path)
p.add_argument("--out", type=Path)
p.add_argument(
    "--expect-registered",
    action="append",
    default=[],
    metavar="ACTOR=SOURCE_NPZ",
    help="also authenticate this actor against their specifically approved wardrobe",
)
args = p.parse_args()
web = args.app / "apps/web/src"
actions = (
    "idle",
    "bow",
    "point",
    "wave",
    "greeting",
    "intro",
    "dialogue",
    "tilt",
    "nod",
)
actors = ("hana", "isol", "seorin", "doyun", "jihu", "hyeonu")
report = {}
expected = dict(entry.split("=", 1) for entry in args.expect_registered)
for actor in actors:
    master = np.load(args.stage / "registration" / actor / "body-front.npz")["image"].astype(
        np.float32
    )
    if actor in expected:
        approved = np.load(expected[actor])["image"]
        if not np.array_equal(master, approved):
            raise ValueError(
                f"{actor} registration differs from the specifically approved wardrobe {expected[actor]}"
            )
    previews = web / "cast-video" / actor
    poster = previews / "poster.webp"
    live = web / "cast-live" / actor / "body.webp"
    report[actor] = {}
    for asset in (live, poster, *[previews / (a + ".mp4") for a in actions]):
        if asset.suffix == ".mp4":
            cap = cv2.VideoCapture(str(asset))
            try:
                success, image = cap.read()
            finally:
                cap.release()
            if not success:
                raise ValueError(f"Could not open {asset}")
        else:
            image = cv2.imread(str(asset))
        if image is None or image.shape != master.shape:
            raise ValueError(f"Wrong dimensions in {asset}")
        # Compare the central body and shoulders, so a matching wall/backdrop
        # cannot conceal a mismatched outfit on the photo visible to the user.
        body = np.s_[76:535, 98:286, :]
        diff = np.abs(master - image)
        mae = round(float(np.mean(diff[body])), 3)
        if mae > 7.5:
            raise ValueError(f"{asset} differs from final body/wardrobe by {mae}")
        report[actor][asset.name] = {
            "bodyMAD": mae,
            "sha256": hashlib.sha256(asset.read_bytes()).hexdigest(),
        }
    print(actor, max(i["bodyMAD"] for i in report[actor].values()), flush=True)
if args.out:
    args.out.write_text(json.dumps(report, indent=2) + "\n")
