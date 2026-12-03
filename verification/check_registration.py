"""Verify that registration and hand observations belong to the restored photographs."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_actor(root, actor):
    body_count = 0
    hand_count = 0
    refs = root / "refs" / actor
    arms = root / "arm-sources" / actor
    for path in sorted((root / "registration" / actor).glob("*.npz")):
        with np.load(path, allow_pickle=False) as registration:
            source = refs / (path.stem + ".png")
            if digest(source) != str(registration["source_sha256"]):
                raise ValueError(f"Registration belongs to a different photograph: {source}")
            if registration["image"].shape != (640, 384, 3):
                raise ValueError(f"Invalid production frame: {path}")
            if registration["joints"].shape != (33, 2):
                raise ValueError(f"Invalid full-body pose: {path}")
            body_count += 1
    for path in sorted(arms.glob("*-hand.json")):
        hand = json.loads(path.read_text())
        if digest(refs / (hand["source"] + ".png")) != hand["source_sha256"]:
            raise ValueError(f"Hand observations belong to a different photograph: {path}")
        if np.shape(hand["points"]) != (21, 2):
            raise ValueError(f"Invalid hand landmarks: {path}")
        if not (arms / (path.stem + "-matte.png")).is_file():
            raise ValueError(f"Missing hand matte: {path}")
        hand_count += 1
    if body_count < 5 or hand_count < 3:
        raise ValueError(f"{actor}: missing registered source poses")
    return body_count, hand_count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("actors", nargs="+")
    args = parser.parse_args()
    for actor in args.actors:
        photos, hands = check_actor(args.work, actor)
        print(f"{actor}: {photos} registered photographs, {hands} hand observations")


if __name__ == "__main__":
    main()
