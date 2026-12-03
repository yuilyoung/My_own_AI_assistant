"""Decode the same held shutter for the six photographic waving and pointing performances."""

import argparse
from pathlib import Path

import cv2
from PIL import Image, ImageDraw, ImageFont

CAST = [
    ("hana", "하나"),
    ("isol", "이솔"),
    ("seorin", "서린"),
    ("doyun", "도윤"),
    ("jihu", "지후"),
    ("hyeonu", "현우"),
]


def board(source, output, font_path):
    card_width, card_height = 240, 400
    sheet = Image.new("RGB", (6 * card_width, 2 * card_height + 112), "#fafafa")
    pen = ImageDraw.Draw(sheet)
    font = ImageFont.truetype(str(font_path), 18)
    for row, (action, label) in enumerate((("wave", "손인사"), ("point", "가리키기"))):
        top = row * (card_height + 56)
        for column, (actor, name) in enumerate(CAST):
            path = source / actor / f"{action}.mp4"
            movie = cv2.VideoCapture(str(path))
            try:
                if not movie.set(cv2.CAP_PROP_POS_FRAMES, 40):
                    raise RuntimeError(path)
                ok, frame = movie.read()
                if not ok:
                    raise RuntimeError(f"Cannot decode frame 40 of {path}")
            finally:
                movie.release()
            photo = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            sheet.paste(
                photo.resize((card_width, card_height), Image.Resampling.LANCZOS),
                (column * card_width, top),
            )
            pen.text(
                (column * card_width + 12, top + card_height + 10),
                f"{name} · {label} · 1.33초",
                font=font,
                fill="#2c2b32",
            )
    sheet.save(output, quality=93, method=6)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument(
        "--font",
        type=Path,
        default=Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    )
    args = cli.parse_args()
    board(args.source, args.output, args.font)
