"""Export mouth and eye transforms in the original photographic stage coordinates."""

import argparse
import json
import math
from pathlib import Path

import numpy as np
from author import ACTORS, SIZE, Take


def export(work, study, repo):
    target = work / "live-tracks"
    target.mkdir(exist_ok=True)
    for actor in ACTORS:
        for action in ("idle", "nod", "tilt"):
            take = Take(actor, action, work, study, repo)
            indices = np.flatnonzero(take.tags == "face")[[6, 7, 8, 9]]
            source = take.points[indices].astype(np.float64)
            coordinates = np.column_stack([source, np.ones(len(source))])
            total = 2 * math.ceil((take.duration * 30 - 1) / 2) + 1
            transforms = []
            for index in range(total):
                points = take.motion(min(index / 30, take.duration))[indices]
                affine = np.linalg.lstsq(coordinates, points, rcond=None)[0].T
                transforms.append(np.round(affine, 7).tolist())
            track = {
                "fps": 30,
                "size": SIZE,
                "transform": "2x3 original xy to frame xy affine",
                "faceIndices": [33, 263, 61, 291],
                "frames": transforms,
            }
            (target / f"{actor}-{action}.json").write_text(
                json.dumps(track, separators=(",", ":")) + "\n"
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("study", type=Path)
    parser.add_argument("repo", type=Path)
    args = parser.parse_args()
    export(args.work, args.study, args.repo)
