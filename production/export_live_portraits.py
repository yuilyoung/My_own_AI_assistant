"""Export live mouth sprites and a contact sheet from the photographed expression rig."""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from photo_expressions import ExpressionRig
from PIL import Image, ImageDraw

NAMES = ["hana", "doyun", "isol", "jihu", "seorin", "hyeonu"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("study", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("proof", type=Path)
    parser.add_argument(
        "--actors",
        nargs="+",
        choices=NAMES,
        default=NAMES,
        help="use a separate output folder for partial authoring",
    )
    args = parser.parse_args()
    markers = {}
    sheet = Image.new("RGB", (1072, len(args.actors) * 132 + 32), "#e4e5e8")
    words = ImageDraw.Draw(sheet)
    for row, actor in enumerate(args.actors):
        d = args.out / actor
        d.mkdir(parents=True, exist_ok=True)
        reg = np.load(args.root / "registration" / actor / "body-front.npz")
        photo = reg["image"]
        face = reg["face"]
        rig = ExpressionRig(args.study, actor, photo, face)
        x, y, x2, y2 = rig.lips.box
        markers[actor] = dict(x=int(x), y=int(y), w=int(x2 - x), h=int(y2 - y))
        converted = Image.fromarray(cv2.cvtColor(photo, cv2.COLOR_BGR2RGB))
        converted.save(d / "body.webp", quality=94, method=5)
        # Encode the base and patches against the same decoded neutral image.
        base = cv2.cvtColor(
            np.asarray(Image.open(d / "body.webp").convert("RGB")), cv2.COLOR_RGB2BGR
        )
        atlas = np.empty(((y2 - y) * 3, (x2 - x) * 8, 3), np.uint8)
        max_error = 0
        for shape in range(3):
            for aperture in range(8):
                frame = rig.render(aperture / 7, shape / 2, 0)
                delta = frame[y:y2, x:x2].astype(float) - photo[y:y2, x:x2]
                slot = np.clip(np.rint(base[y:y2, x:x2] + delta), 0, 255).astype(np.uint8)
                atlas[
                    (y2 - y) * shape : (y2 - y) * (shape + 1),
                    (x2 - x) * aperture : (x2 - x) * (aperture + 1),
                ] = slot
                rim = np.vstack([delta[0], delta[-1], delta[:, 0], delta[:, -1]])
                max_error = max(max_error, abs(rim).max())
        assert max_error == 0, f"{actor}: patch edge leaked"
        Image.fromarray(cv2.cvtColor(atlas, cv2.COLOR_BGR2RGB)).save(
            d / "mouth.webp", lossless=True, method=6
        )
        px, py = face[1].round().astype(int)
        for col, (op, rd, blink) in enumerate(
            [(0, 0.5, 0), (0.35, 0.5, 0), (0.7, 0, 0), (1, 1, 0), (0.75, 0.5, 1)]
        ):
            fr = rig.render(op, rd, blink)
            area = Image.fromarray(
                cv2.cvtColor(fr[py - 36 : py + 38, px - 40 : px + 40], cv2.COLOR_BGR2RGB)
            ).resize((124, 116), Image.Resampling.LANCZOS)
            sheet.paste(area, (82 + col * 138, 32 + row * 132))
        words.text((8, 40 + row * 132), actor, fill="#191923")
        # Show an unretouched full body at native aspect.
        sheet.paste(converted.resize((72, 120), Image.Resampling.LANCZOS), (835, 32 + 132 * row))
    for i, s in enumerate(["quiet", "slightly open", "wide", "rounded", "blink + speaking"]):
        words.text((82 + i * 138, 7), s, fill="#191923")
    (args.out / "layout.json").write_text(json.dumps(markers, indent=2) + "\n")
    sheet.crop((0, 0, 925, sheet.height)).save(args.proof, quality=93)


if __name__ == "__main__":
    main()
