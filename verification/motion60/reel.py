"""Build side-by-side normal-speed AVC evidence from the two released clip banks."""

import argparse
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

p = argparse.ArgumentParser()
p.add_argument("before", type=Path)
p.add_argument("after", type=Path)
p.add_argument("out", type=Path)
args = p.parse_args()
cols = 3
names = [
    ("hana", "하나"),
    ("isol", "이솔"),
    ("seorin", "서린"),
    ("doyun", "도윤"),
    ("jihu", "지후"),
    ("hyeonu", "현우"),
]
w, h = 1260, 940
ko = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
kob = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
f_head = ImageFont.truetype(kob, 26, index=1)
f_title = ImageFont.truetype(kob, 19, index=1)
f_label = ImageFont.truetype(ko, 16, index=1)
f_foot = ImageFont.truetype(ko, 17, index=1)
cv2.setNumThreads(1)
schemes = {
    "wave": ("손인사", "손목 올리기 · 손바닥 열기 · 팔 내리기"),
    "bow": ("서서 인사하기", "고개 숙이기 · 상체 기울이기 · 일어서기"),
}
# Fixed 204×340 complete body, positioned within each of six pairs.
tw, th = 201, 335


def underlay(action):
    s = Image.new("RGB", (w, h), "#101822")
    d = ImageDraw.Draw(s)
    d.text(
        (15, 8), f"전신 동작 비교   /   {schemes[action][0]}", font=f_head, fill="white"
    )
    d.text((15, 54), schemes[action][1], font=f_label, fill="#bdc9d2")
    for i, (_, title) in enumerate(names):
        ax = i % 3 * 417 + 8
        ay = i // 3 * 406 + 86
        d.rounded_rectangle((ax, ay, ax + 411, ay + 392), radius=6, fill="#1c2833")
        d.text((ax + 9, ay + 4), title, font=f_title, fill="white")
        d.text((ax + 8, ay + 29), "이전 · 30fps", font=f_label, fill="#e8cbc0")
        d.text((ax + 212, ay + 29), "수정 · 60fps", font=f_label, fill="#a7e6c5")
    d.text(
        (15, 903),
        "같은 시간, 정상 속도 재생. 왼쪽은 1/30초마다, 오른쪽은 1/60초마다 갱신합니다. 먼저 끝난 동작은 마지막 자세를 유지합니다.",
        font=f_foot,
        fill="#c7d3db",
    )
    return np.ascontiguousarray(np.asarray(s)[:, :, ::-1]), s


args.out.parent.mkdir(parents=True, exist_ok=True)
encoder = subprocess.Popen(
    [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-s",
        f"{w}x{h}",
        "-r",
        "60",
        "-i",
        "-",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "22",
        "-threads",
        "2",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(args.out),
    ],
    stdin=subprocess.PIPE,
)
for action in schemes:
    vf = [
        cv2.VideoCapture(
            str(root / n / (action + ".mp4")),
            cv2.CAP_FFMPEG,
            [cv2.CAP_PROP_N_THREADS, 1],
        )
        for n, _ in names
        for root in [args.before, args.after]
    ]
    assert all(
        v.isOpened() and abs(v.get(cv2.CAP_PROP_FPS) - (30, 60)[i % 2]) < 1e-3
        for i, v in enumerate(vf)
    )
    frames = max(
        round(v.get(cv2.CAP_PROP_FRAME_COUNT) * (2, 1)[i % 2]) for i, v in enumerate(vf)
    )
    base, tm = underlay(action)
    last = [None] * len(vf)
    for f in range(frames):
        canvas = base.copy()
        for k, v in enumerate(vf):
            ret, img = (False, None) if k % 2 == 0 and f % 2 else v.read()
            if ret:
                last[k] = cv2.resize(img, (tw, th), interpolation=cv2.INTER_AREA)
            i = k // 2
            ax = i % 3 * 417 + 8
            ay = i // 3 * 406 + 86
            x0 = ax + 4 + 204 * (k % 2)
            y0 = ay + 54
            canvas[y0 : y0 + th, x0 : x0 + tw] = last[k]
        cv2.putText(
            canvas,
            f"{f / 60:.3f} s   /   F{f:03d}",
            (w - 248, 50),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (218, 224, 226),
            1,
            cv2.LINE_AA,
        )
        encoder.stdin.write(canvas.tobytes())
    for v in vf:
        v.release()
    print(action, frames, flush=True)
encoder.stdin.close()
if encoder.wait():
    raise RuntimeError("ffmpeg encoding failed")
