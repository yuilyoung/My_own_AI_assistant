"""Compare two released sets at identical native frame numbers and camera coordinates."""

import argparse
import json
import subprocess
from fractions import Fraction
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

TAKES = (
    ("hana", "하나", "bow", "목례", 150),
    ("isol", "이솔", "wave", "손인사", 180),
    ("seorin", "서린", "greeting", "인사말", 180),
    ("doyun", "도윤", "point", "가리키기", 160),
    ("jihu", "지후", "nod", "끄덕임", 126),
    ("hyeonu", "현우", "dialogue", "대화", 150),
    ("jihu", "지후", "bow", "목례 · 머리 윤곽", 150),
)
WIDTH, HEIGHT = 1120, 648
BG, TEXT, DIM = (25, 27, 30), (243, 245, 248), (188, 195, 201)
FONTS = Path("/usr/share/fonts/opentype/noto")


def label(size):
    return ImageFont.truetype(str(FONTS / "NotoSansCJK-Regular.ttc"), size, index=1)


def rectangle(center, w, h):
    x = max(0, min(384 - w, round(center[0] - w / 2)))
    y = max(0, min(640 - h, round(center[1] - h / 2)))
    return x, y, x + w, y + h


def components(actor, action, before_arm, after_arm, registration):
    with np.load(registration / actor / "body-front.npz") as sample:
        face, joints = sample["face"], sample["joints"]
    nose = face[1]
    chest = joints[[11, 12]].mean(axis=0)
    hip = joints[[23, 24]].mean(axis=0)
    head = rectangle([nose[0], nose[1] + 29], 108, 140)
    if actor == "jihu" and action == "bow":
        head = rectangle([nose[0] - 6, nose[1] + 41], 144, 186)
    arm_points = None
    if action in ("wave", "point"):
        arm_points = []
        for folder in (before_arm, after_arm):
            samples = json.loads((folder / actor / f"{action}.json").read_text())[
                "joints"
            ]
            arm_points.append(
                np.asarray([np.asarray(q["hand_points"]).mean(axis=0) for q in samples])
            )
    cloth = rectangle([chest[0], 0.45 * chest[1] + 0.55 * hip[1]], 108, 112)
    return head, cloth, arm_points


def render(args):
    cv2.setNumThreads(1)
    big, small = label(25), label(17)
    with subprocess.Popen(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{WIDTH}x{HEIGHT}",
            "-r",
            "60",
            "-i",
            "pipe:",
            "-an",
            "-c:v",
            "libx264",
            "-threads",
            "2",
            "-preset",
            "fast",
            "-crf",
            "11",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(args.output),
        ],
        stdin=subprocess.PIPE,
    ) as proc:
        for actor, name, take, title, count in TAKES:
            files = [root / actor / f"{take}.mp4" for root in (args.before, args.after)]
            caps = [cv2.VideoCapture(str(p)) for p in files]
            if any(abs(c.get(cv2.CAP_PROP_FPS) - 60) > 0.001 for c in caps):
                raise ValueError(f"Expected native 60fps sources for {actor}/{take}")
            count = min(count, *(int(c.get(cv2.CAP_PROP_FRAME_COUNT)) for c in caps))
            head, jacket, arm_points = components(
                actor, take, args.before_arm, args.after_arm, args.registration
            )
            base = Image.new("RGB", (WIDTH, HEIGHT), BG)
            draw = ImageDraw.Draw(base)
            draw.line((560, 18, 560, HEIGHT - 18), fill=(67, 72, 78))
            for side, version in enumerate(("기존", "수정")):
                left = side * 560
                draw.text(
                    (left + 15, 7),
                    f"{name} · {title}    {version}",
                    fill=TEXT,
                    font=big,
                )
                draw.text((left + 345, 41), "얼굴·옷깃", fill=DIM, font=small)
                draw.text(
                    (left + 345, 338),
                    "손·소매" if arm_points is not None else "몸통·옷감",
                    fill=DIM,
                    font=small,
                )
            for frame in range(count):
                image = base.copy()
                target = jacket
                if arm_points is not None:
                    centre = np.mean([a[frame] for a in arm_points], axis=0)
                    target = rectangle(centre, 82, 92)
                for side, cap in enumerate(caps):
                    valid, bgr = cap.read()
                    if not valid:
                        raise ValueError(f"Incomplete {files[side]}")
                    im = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
                    left = side * 560
                    image.paste(
                        im.resize((320, 533), Image.Resampling.LANCZOS), (left + 12, 62)
                    )
                    image.paste(
                        im.crop(head).resize((203, 263), Image.Resampling.BICUBIC),
                        (left + 345, 66),
                    )
                    piece = im.crop(target)
                    piece = piece.resize(
                        (203, round(piece.height * 203 / piece.width)),
                        Image.Resampling.BICUBIC,
                    )
                    image.paste(piece, (left + 345, 368))
                draw = ImageDraw.Draw(image)
                draw.text(
                    (16, 604),
                    f"60 fps    {float(Fraction(frame, 60)):.2f}초",
                    fill=DIM,
                    font=small,
                )
                if args.stills and frame == min(count - 1, 64):
                    args.stills.mkdir(parents=True, exist_ok=True)
                    image.save(args.stills / f"{actor}-{take}.webp", quality=94)
                proc.stdin.write(image.tobytes())
            for cap in caps:
                cap.release()
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Encoding the comparison failed")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for arg in ("before", "after", "before_arm", "after_arm", "registration", "output"):
        ap.add_argument(arg, type=Path)
    ap.add_argument("--stills", type=Path)
    render(ap.parse_args())
