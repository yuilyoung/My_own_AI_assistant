import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from qa_landmarks import landmark_at

before, after = map(Path, sys.argv[1:3])
out = Path(sys.argv[3])
q = Path(__file__).resolve().parent
names = [
    ("hana", "하나", "wave", 73),
    ("doyun", "도윤", "wave", 62),
    ("isol", "이솔", "point", 15),
    ("jihu", "지후", "point", 16),
    ("seorin", "서린", "wave", 19),
    ("hyeonu", "현우", "wave", 19),
]
titles = {"wave": "손인사", "point": "가리키기", "bow": "인사", "dialogue": "대화"}
f = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
fb = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
t = ImageFont.truetype(fb, 25, index=1)
small = ImageFont.truetype(f, 16, index=1)
hl = ImageFont.truetype(fb, 18, index=1)
width, height = 1250, 1260
board = Image.new("RGB", (width, height), "#f6f5f1")
draw = ImageDraw.Draw(board)
draw.text((14, 7), "동일 시점의 실제 재생 프레임", font=t, fill="#142331")
draw.text(
    (15, 43),
    "배포 전후 영상을 직접 디코딩한 뒤 손목·얼굴을 따라 잘랐습니다. 각 쌍은 같은 인물·동작·프레임입니다.",
    font=small,
    fill="#354452",
)
for a, x in [("손과 소매", 113), ("숙이는 도중의 얼굴", 482), ("대사 중 입과 턱", 855)]:
    draw.text((x, 76), a, font=hl, fill="#182733")
    for z, label in enumerate(("이전", "수정")):
        draw.text(
            (x + z * 169, 105),
            label,
            font=small,
            fill="#775342" if not z else "#397451",
        )
for ri, (n, name, arm, kf) in enumerate(names):
    y = 134 + ri * 181
    draw.line((14, y - 2, width - 14, y - 2), fill="#d4d7d1")
    draw.text((15, y + 10), name, font=hl, fill="#142331")
    draw.text((15, y + 45), titles[arm], font=small, fill="#44515b")
    for ci, (action, fr) in enumerate(
        (
            (arm, kf),
            ("bow", 21 if n not in ["jihu", "hyeonu"] else 23),
            ("dialogue", 10),
        )
    ):
        xx = [114, 483, 856][ci]
        draw.text(
            (xx, y + 3),
            f"{titles[action]}  ·  F{fr}  ·  {fr / 30:.2f}초",
            font=small,
            fill="#44515b",
        )
        for z, (r, phase) in enumerate([(before, "before"), (after, "after")]):
            c = cv2.VideoCapture(str(r / n / (action + ".mp4")))
            nf = round(c.get(cv2.CAP_PROP_FRAME_COUNT))
            assert fr < nf
            c.set(cv2.CAP_PROP_POS_FRAMES, fr)
            ok, im = c.read()
            c.release()
            assert ok
            rows = json.loads((q / phase / "metrics" / f"{n}-{action}.json").read_text())["samples"]
            valid = [s for s in rows if "nose" in s]

            if ci == 0:
                ctr = (
                    0.48 * landmark_at(valid, fr, "wrist")
                    + 0.28 * landmark_at(valid, fr, "index")
                    + 0.24 * landmark_at(valid, fr, "elbow")
                )
                sp = 100
            else:
                ctr = (
                    landmark_at(valid, fr, "nose") * 0.81
                    + landmark_at(valid, fr, "shoulder") * 0.19
                )
                sp = 137
            cx, cy = ctr.round().astype(int)
            x0 = int(np.clip(cx - sp // 2, 0, 384 - sp))
            y0 = int(np.clip(cy - sp // 2, 0, 640 - sp))
            # Constant crop size for each matched pair, unchanged aspect ratio.
            tile = Image.fromarray(
                cv2.cvtColor(im[y0 : y0 + sp, x0 : x0 + sp], cv2.COLOR_BGR2RGB)
            ).resize((141, 141), Image.Resampling.LANCZOS)
            board.paste(tile, (xx + 169 * z, y + 30))
draw.text(
    (16, 1231),
    "384 × 640 입력. 손의 흐림과 윤곽은 재생 속도·확대율에 따라 다르게 보일 수 있습니다.",
    font=small,
    fill="#44515b",
)
board.save(out, quality=92, method=6)
