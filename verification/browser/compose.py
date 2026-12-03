"""Compose labeled proof sheets using the captured app pixels and their native timestamps."""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("output", type=Path)
parser.add_argument(
    "--font",
    type=Path,
    default=Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
)
parser.add_argument(
    "--bold",
    type=Path,
    default=Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"),
)
args = parser.parse_args()
source = Path(__file__).resolve().parent
actors = (
    ("hana", "하나"),
    ("isol", "이솔"),
    ("seorin", "서린"),
    ("doyun", "도윤"),
    ("jihu", "지후"),
    ("hyeonu", "현우"),
)
out = args.output
out.mkdir(exist_ok=True, parents=True)


def font(size, heavy=False):
    return ImageFont.truetype(str(args.bold if heavy else args.font), size, index=1)


def make(size, title, subtitle):
    image = Image.new("RGB", size, "#f7f6f9")
    draw = ImageDraw.Draw(image)
    draw.text((25, 15), title, font=font(30, True), fill="#282330")
    draw.text((26, 63), subtitle, font=font(16), fill="#504a59")
    return image, draw


def tile(sheet, path, x, y, w, h):
    im = Image.open(path).convert("RGB")
    im.thumbnail((w, h), Image.Resampling.LANCZOS)
    sheet.paste(im, (x + (w - im.width) // 2, y + (h - im.height) // 2))


def caption(draw, x, y, text, sz=20):
    draw.text((x, y), text, font=font(sz, True), fill="#332e39")


def save(sheet, name):
    path = out / name
    sheet.save(path, quality=90, method=6)
    print(path, path.stat().st_size)


sheet, d = make(
    (1160, 1555),
    "캐릭터 프로필",
    "데스크톱 첫 방문 화면에서 같은 여섯 카드를 캡처했습니다.",
)
for i, (version, label) in enumerate((("before", "이전 공개 버전"), ("after", "새 버전"))):
    y = 105 + i * 716
    caption(d, 26, y, label, 21)
    tile(sheet, source / version / "desktop-cards.png", 26, y + 35, 1108, 671)
save(sheet, "cast-motion-gallery.webp")

sheet, d = make(
    (1492, 1038),
    "여섯 캐릭터의 전신 인사",
    "각 캐릭터에서 인사하기를 누른 뒤 같은 시점인 1.10초에 재생을 멈췄습니다.",
)
for i, (actor, name) in enumerate(actors):
    x = 24 + i % 3 * 487
    y = 104 + i // 3 * 460
    caption(d, x, y, name)
    for j, (version, label) in enumerate((("before", "이전"), ("after", "새 버전"))):
        left = x + j * 233
        d.text((left, y + 34), label, font=font(15), fill="#5c5465")
        tile(sheet, source / version / (actor + "-11.png"), left, y + 62, 226, 370)
save(sheet, "cast-motion-bows.webp")

sheet, d = make(
    (914, 1040),
    "휴대폰에서 본 전신 인사",
    "이솔 · Pixel 7 화면 크기 · 영상 재생 1.10초",
)
for i, (version, label) in enumerate((("before", "이전"), ("after", "새 버전"))):
    x = 26 + i * 441
    caption(d, x, 104, label)
    tile(sheet, source / version / "mobile-preview.png", x, 143, 412, 864)
save(sheet, "cast-motion-mobile.webp")

import json

sheet, d = make(
    (1080, 775),
    "인사 도중 자기소개를 눌렀을 때",
    "서린의 인사 영상 1.10초에서 새 음성을 선택했습니다. 숫자는 선택 후 실제 경과 시간입니다.",
)
for row, (version, label) in enumerate((("before", "이전"), ("after", "새 버전"))):
    y = 107 + row * 322
    caption(d, 26, y, label)
    times = json.loads((source / version / "desktop-cut-ms.json").read_text())
    for j, ms in enumerate(times):
        x = 22 + j * 208
        tile(sheet, source / version / f"desktop-cut-{j}.png", x, y + 32, 187, 256)
        d.text((x + 11, y + 292), f"{ms} ms", font=font(15), fill="#524a5c")
save(sheet, "cast-motion-cut.webp")
