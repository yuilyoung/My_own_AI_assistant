"""Measure the two costume changes throughout decoded films, including while the actor moves."""

import argparse
import json
import subprocess
from pathlib import Path

import numpy as np


def costume_pixels(path, actor):
    # Normalize camera sizes with an area filter. The two fixed rectangles
    # sample Hana's raspberry skirt and Seorin's blue lapels in this studio.
    width, height = 96, 160
    raw = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-threads",
            "1",
            "-i",
            str(path),
            "-map",
            "0:v:0",
            "-vf",
            f"scale={width}:{height}:flags=area",
            "-threads",
            "1",
            "-pix_fmt",
            "rgb24",
            "-f",
            "rawvideo",
            "-",
        ]
    )
    frames = np.frombuffer(raw, dtype=np.uint8).reshape(-1, height, width, 3)
    if actor == "hana":
        patch = frames[:, 81:99, 41:55].astype(np.int16)
        red, green, blue = np.moveaxis(patch, -1, 0)
        cloth = (red > green + 12) & (red > blue + 4) & (red < 175)
    else:
        patch = np.concatenate(
            (frames[:, 38:58, 35:42], frames[:, 38:58, 54:61]), axis=2
        )
        patch = patch.astype(np.int16)
        red, green, blue = np.moveaxis(patch, -1, 0)
        cloth = (blue > red + 15) & (blue > green + 5)
    return cloth.mean(axis=(1, 2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = {}
    for actor in ("hana", "seorin"):
        result[actor] = {}
        for take in (
            "idle",
            "bow",
            "wave",
            "point",
            "tilt",
            "nod",
            "greeting",
            "intro",
            "dialogue",
        ):
            path = args.after / actor / (take + ".mp4")
            pair = [
                costume_pixels(root / actor / path.name, actor)
                for root in (args.before, args.after)
            ]
            result[actor][path.stem] = {
                era: {
                    "frames": len(values),
                    "minimum_percent": round(float(values.min()) * 100, 1),
                    "median_percent": round(float(np.median(values)) * 100, 1),
                    "maximum_percent": round(float(values.max()) * 100, 1),
                }
                for era, values in zip(("before", "after"), pair)
            }
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
