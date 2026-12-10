"""Compose the matched Chromium frames produced by painted.py into the Korean comparison sheet."""

from argparse import ArgumentParser
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

p = ArgumentParser()
p.add_argument("captures", type=Path)
p.add_argument("output", type=Path)
args = p.parse_args()
cols = [
    ("hana", "하나", (0.14, 0, 0.84, 0.66)),
    ("isol", "이솔", (0.19, 0, 0.92, 0.72)),
    ("seorin", "서린", (0.235, 0, 0.735, 0.50)),
]
w, h = 1370, 1190
im = Image.new("RGB", (w, h), "#f6f4f0")
d = ImageDraw.Draw(im)


def font(size, bold=False):
    return ImageFont.truetype(
        "/usr/share/fonts/opentype/noto/NotoSansCJK-"
        + ("Bold" if bold else "Regular")
        + ".ttc",
        size,
        index=1,
    )


def txt(x, y, s, size, b=False, c="#1b262a", anchor=None):
    d.text((x, y), s, font=font(size, b), fill=c, anchor=anchor)


def paste(art, box, rect):
    x, y, width, height = rect
    with Image.open(art) as pic:
        g = pic.convert("RGB")
        if box:
            crop = [round(v * g.width) for v in box]
            g = g.crop(crop)
        # Preserve the source aspect ratio and all of the registered crop on both sides.
        thumb = ImageOps.contain(g, (width, height), Image.Resampling.LANCZOS)
        im.paste(
            thumb, (x + (width - thumb.width) // 2, y + (height - thumb.height) // 2)
        )


txt(34, 18, "그림 캐릭터의 인사", 35, True)
txt(
    35,
    71,
    "Chromium  |  같은 배우와 시각을 전후로 비교한 실제 데모 화면",
    18,
    c="#415259",
)
start, cell, gap = 123, 195, 13
for i, (a, name, crop) in enumerate(cols):
    x = start + i * (2 * cell + gap)
    txt(x + cell, 121, name, 24, True, anchor="ms")
    for z, label, hue in [(0, "이전", "#63615e"), (1, "수정", "#00746c")]:
        txt(x + cell * (z + 0.5), 154, label, 16, True, hue, anchor="ms")
        d.line((x + z * cell + 3, 164, x + (z + 1) * cell - 3, 164), fill=hue, width=2)
rows = [(0, "시작"), (29, "숙이기"), (63, "인사"), (99, "복귀")]
for i, (fr, label) in enumerate(rows):
    y = 173 + i * 166
    txt(33, y + 51, label, 17, True)
    txt(33, y + 79, f"{fr / 60:.2f}초", 17, c="#415259")
    for j, (a, name, crop) in enumerate(cols):
        x = start + j * (cell * 2 + gap)
        for z, v in enumerate(("old", "new")):
            paste(
                args.captures / v / a / f"bow-{fr:03}.png",
                crop,
                (x + z * cell, y, cell, 158),
            )
y = 839
txt(33, y + 35, "원본 화각", 17, True)
txt(33, y + 63, "1.05초", 17, c="#415259")
for j, (a, name, crop) in enumerate(cols):
    x = start + j * (cell * 2 + gap)
    for z, v in enumerate(("old", "new")):
        paste(args.captures / v / a / "bow-063.png", None, (x + z * cell, y, cell, 146))
d.line((34, 998, 1335, 998), fill="#9ca9a3")
txt(34, 1010, "이솔의 손인사", 21, True)
txt(34, 1053, "팔꿈치 → 손목 → 손가락", 15, c="#415259")
for j, fr in enumerate((9, 15, 23, 40, 54)):
    width = 197
    x = 295 + j * 207
    paste(
        args.captures / "new" / "isol" / f"greeting-{fr:03}.png",
        None,
        (x, 1009, width, 145),
    )
    txt(x + width / 2, 1174, f"{fr / 60:.2f}초", 14, c="#415259", anchor="ms")
im.save(args.output, "WEBP", quality=86, method=6)
