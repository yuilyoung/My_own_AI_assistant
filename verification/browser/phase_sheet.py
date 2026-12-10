"""Make a browser verification sheet from actual presented-frame traces and screenshots."""

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("traces", type=Path, help="folder containing before and after")
p.add_argument("out", type=Path)
a = p.parse_args()
fontdir = Path("/usr/share/fonts/opentype/noto")


def font(size, bold=False):
    return ImageFont.truetype(
        str(fontdir / f"NotoSansCJK-{'Bold' if bold else 'Regular'}.ttc"), size, index=1
    )


im = Image.new("RGB", (1160, 677), "#f9f8f5")
draw = ImageDraw.Draw(im)


def label(x, y, t, s, fill="#272b35", bold=False):
    draw.text((x, y), t, font=font(s, bold), fill=fill)


label(32, 19, "실시간 한국어 답변으로 넘어갈 때의 전신 움직임", 32, bold=True)
label(
    33, 72, "서린 · 같은 대기 영상을 이어서 표시한 네 전환의 미디어 시각 · Playwright Chromium", 17
)
for i, (device, name) in enumerate([("desktop", "데스크톱"), ("mobile", "모바일 · Pixel 7")]):
    x = 30 + i * 567
    label(x, 120, name, 23, bold=True)
    for j, (version, tag) in enumerate([("before", "이전 30fps"), ("after", "변경 후 60fps")]):
        xx = x + j * 268
        item = next(
            q
            for q in json.loads((a.traces / version / "phase.json").read_text())
            if q["device"] == device
        )
        label(xx, 168, tag, 18, "#48626c", True)
        shot = Image.open(a.traces / version / f"{device}-live-idle.png").convert("RGB")
        shot.thumbnail((239, 265), Image.Resampling.LANCZOS)
        im.paste(shot, (xx + (239 - shot.width) // 2, 208))
        seq = item["timeline"]
        for row, at in enumerate(["대기 → 음성 시작", "음성 종료 → 대기"]):
            yy = 493 + 70 * row
            label(xx, yy, at, 15, "#5d6370")
            label(
                xx,
                yy + 24,
                f"{seq[row]['last']:.2f}초 → {seq[row + 1]['first']:.2f}초",
                19,
                bold=True,
            )
    if i == 0:
        draw.line((567, 126, 567, 630), fill="#ced2d0", width=1)
label(
    32,
    638,
    "표시 시각은 각 전환 직전·직후의 합성 프레임에서 읽었습니다. 실제 한국어 녹음을 재생한 동일한 답변 시나리오입니다.",
    15,
    "#545965",
)
im.save(a.out, quality=90, method=6)
