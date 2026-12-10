"""Pair matching native desktop and mobile screenshots from browser.py --stills."""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw
from reel import BG, DIM, TEXT, label

CAST = (
    ("hana", "하나"),
    ("isol", "이솔"),
    ("seorin", "서린"),
    ("doyun", "도윤"),
    ("jihu", "지후"),
    ("hyeonu", "현우"),
)


def sheet(before, after, out):
    image = Image.new("RGB", (970, 660), BG)
    draw = ImageDraw.Draw(image)
    regular, small, title = label(20), label(15), label(25)
    draw.text((15, 7), "목례 1.10초 · 같은 시점의 앱 화면", font=title, fill=TEXT)
    for index, (actor, name) in enumerate(CAST):
        row, col = divmod(index, 3)
        prefix = "mobile-" if row else ""
        x, y = 12 + col * 322, 48 + row * 304
        profile = "모바일" if row else "데스크톱"
        draw.text((x, y), f"{name} · {profile}", font=regular, fill=TEXT)
        for side, (base, caption) in enumerate(((before, "기존"), (after, "수정"))):
            with Image.open(base / f"{prefix}{actor}-11.png") as stage:
                display = stage.convert("RGB")
            display.thumbnail((150, 240), Image.Resampling.LANCZOS)
            left = x + 157 * side
            image.paste(display, (left + (150 - display.width) // 2, y + 35))
            draw.text((left + 56, y + 273), caption, font=small, fill=DIM)
    image.save(out, quality=94, method=6)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("before", "after", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    sheet(args.before, args.after, args.out)
