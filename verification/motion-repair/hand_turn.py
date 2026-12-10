"""Decode fixed-camera crops of a wrist turn from both release MP4s."""

import argparse
from pathlib import Path

import cv2
from PIL import Image, ImageDraw, ImageFont

FRAMES = (36, 40, 44, 50, 60, 76)
CROPS = (
    ("isol", "wave", (8, 95, 222, 333)),
    ("seorin", "point", (2, 94, 216, 332)),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous_video", type=Path)
    parser.add_argument("current_video", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    width, height = 214, 238
    gap, header = 4, 26
    image = Image.new(
        "RGB", ((width + gap) * len(FRAMES) - gap, 4 * (height + header + gap)), "#1c2026"
    )
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=17)
    for i, (actor, gesture, crop) in enumerate(CROPS):
        for j, (root, version) in enumerate(
            ((args.previous_video, "Before"), (args.current_video, "After"))
        ):
            cap = cv2.VideoCapture(str(root / actor / (gesture + ".mp4")))
            y = (2 * i + j) * (height + header + gap)
            try:
                for n, frame in enumerate(FRAMES):
                    cap.set(cv2.CAP_PROP_POS_FRAMES, frame)
                    ok, pixels = cap.read()
                    if not ok:
                        raise ValueError(f"Missing frame {frame} in {root}/{actor}/{gesture}")
                    x = n * (width + gap)
                    tile = Image.fromarray(cv2.cvtColor(pixels, cv2.COLOR_BGR2RGB)).crop(crop)
                    label = (
                        f"{actor.capitalize()} {gesture}   {version}"
                        if n == 0
                        else f"F{frame}   {frame / 60:.3f} s"
                    )
                    draw.text((x + 5, y + 2), label, font=font, fill="white")
                    image.paste(tile, (x, y + header))
            finally:
                cap.release()
    image.save(args.output, lossless=True, method=5)


if __name__ == "__main__":
    main()
