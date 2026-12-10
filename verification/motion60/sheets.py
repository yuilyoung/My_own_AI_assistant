"""Compose timestamp-aligned browser screenshots and crops of the released media."""

import argparse
from pathlib import Path

import cv2
from PIL import Image, ImageDraw, ImageFont, ImageOps

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("before", type=Path)
p.add_argument("after", type=Path)
p.add_argument("screens", type=Path)
p.add_argument("dest", type=Path)
a = p.parse_args()
regular = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
bold = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"


def font(s, heavy=False):
    return ImageFont.truetype(bold if heavy else regular, s, index=1)


def base(w, h, name, subtitle):
    im = Image.new("RGB", (w, h), "#f7f5f1")
    d = ImageDraw.Draw(im)
    d.text((24, 13), name, font=font(31, True), fill="#172023")
    d.text((25, 61), subtitle, font=font(17), fill="#394449")
    return im, d


def pastefit(sheet, img, xy, wh):
    rect = ImageOps.contain(img, wh, Image.Resampling.LANCZOS)
    sheet.paste(
        rect, (xy[0] + (wh[0] - rect.width) // 2, xy[1] + (wh[1] - rect.height) // 2)
    )


def write(img, name):
    img.save(a.dest / name, quality=88, method=5)


actors = [
    ("hana", "하나"),
    ("isol", "이솔"),
    ("seorin", "서린"),
    ("doyun", "도윤"),
    ("jihu", "지후"),
    ("hyeonu", "현우"),
]
im, d = base(
    1190,
    1112,
    "브라우저에서 본 인사",
    "Windows 웹 번들에서 같은 인물의 인사를 1.100초에 멈췄습니다. 각 쌍은 왼쪽이 이전, 오른쪽이 수정본입니다.",
)
for row, (device, label) in enumerate(
    [("desktop", "데스크톱"), ("mobile", "Pixel 7 에뮬레이션")]
):
    yy = 102 + row * 502
    d.text((24, yy), label, font=font(22, True), fill="#234f54")
    for i, (actor, name) in enumerate(actors):
        x = 20 + (i % 3) * 388
        y = 145 + row * 502 + i // 3 * 228
        d.text((x + 7, y), name, font=font(18, True), fill="#263039")
        for j, v in enumerate(("before", "after")):
            prefix = "mobile-" if row else ""
            src = Image.open(a.screens / v / (prefix + actor + "-11.png")).convert(
                "RGB"
            )
            pastefit(im, src, (x + j * 179, y + 34), (172, 183))
write(im, "cast-60fps-browsers.webp")
im, d = base(
    1532,
    788,
    "무료 데모의 여섯 프로필",
    "왼쪽은 데스크톱, 오른쪽은 Pixel 7 에뮬레이션의 실제 갤러리입니다. 선택된 서린에 체크 표시가 있습니다.",
)
for device, xy, wh in [
    ("desktop", (20, 102), (1108, 671)),
    ("mobile", (1136, 102), (376, 390)),
]:
    source = Image.open(a.screens / "after" / (device + "-cards.png")).convert("RGB")
    pastefit(im, source, xy, wh)
write(im, "cast-60fps-cards.webp")

# Orient each crop identically in both takes. The media time is exact; a 30 Hz movie
# displays floor(t*30) until the next PTS, including at 60 Hz odd-frame instants.
im, d = base(
    1170,
    1399,
    "손목·고개·옷자락을 확대한 영상 프레임",
    "앱이 재생하는 MP4에서 같은 위치를 잘라 같은 배율로 확대했습니다. 네 시점 모두 실제 디코딩한 화면입니다.",
)
for row, (actor, act, title, box, times) in enumerate(
    [
        (
            "isol",
            "wave",
            "이솔 · 손을 올리고 펴는 구간",
            (0, 70, 207, 248),
            [55, 68, 92, 109],
        ),
        (
            "seorin",
            "bow",
            "서린 · 고개를 숙이고 돌아오는 구간",
            (117, 22, 282, 187),
            [33, 66, 85, 109],
        ),
        (
            "hana",
            "bow",
            "하나 · 손과 치맛자락이 겹치는 구간",
            (83, 340, 163, 430),
            [33, 45, 57, 75],
        ),
    ]
):
    y = 107 + row * 427
    d.text((24, y), title, font=font(21, True), fill="#234f54")
    for j, tick in enumerate(times):
        x = 137 + j * 250
        d.text((x, y + 43), f"{tick / 60:.3f} s", font=font(16), fill="#34454c")
        for k, (root, fps) in enumerate([(a.before, 30), (a.after, 60)]):
            cap = cv2.VideoCapture(
                str(root / actor / (act + ".mp4")),
                cv2.CAP_FFMPEG,
                [cv2.CAP_PROP_N_THREADS, 1],
            )
            frame = tick * fps // 60
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame)
            ok, img = cap.read()
            assert ok
            cap.release()
            # Match physical pixels and framing, with no moving tracker or digital recentering.
            crop = Image.fromarray(img[:, :, ::-1]).crop(box)
            pastefit(im, crop, (x, y + 73 + k * 163), (188, 151))
            if not j:
                d.text(
                    (29, y + 129 + k * 163),
                    f"{fps}fps",
                    font=font(21, True),
                    fill="#4e5559",
                )
write(im, "cast-60fps-detail.webp")
