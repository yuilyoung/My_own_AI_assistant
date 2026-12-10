"""Review the exposed backdrop around Jihu's hair in one fixed native-camera crop."""

import argparse
import hashlib
from pathlib import Path

import cv2
from PIL import Image, ImageDraw
from reel import BG, DIM, TEXT, label

FRAMES = (30, 34, 37, 40, 44)
BOX = (151, 40, 292, 171)


def sheet(movies, out):
    left = 145
    cell = 157
    chart = Image.new("RGB", (left + cell * len(FRAMES), 492), BG)
    draw = ImageDraw.Draw(chart)
    for index, number in enumerate(FRAMES):
        draw.text(
            (left + cell * index + 6, 7),
            f"{number}f  ·  {number / 60:.2f}초",
            font=label(16),
            fill=TEXT,
        )
    for row, (title, movie) in enumerate(movies):
        cap = cv2.VideoCapture(str(movie))
        if cap.get(cv2.CAP_PROP_FPS) != 60:
            raise ValueError(movie)
        digest = hashlib.sha256(movie.read_bytes()).hexdigest()
        y = 37 + row * 151
        draw.text((11, y + 46), title, font=label(17), fill=TEXT)
        draw.text((11, y + 76), digest[:10], font=label(13), fill=DIM)
        for col, number in enumerate(FRAMES):
            cap.set(cv2.CAP_PROP_POS_FRAMES, number)
            valid, bgr = cap.read()
            if not valid:
                raise ValueError((movie, number))
            native = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)).crop(BOX)
            chart.paste(
                native.resize((154, 143), Image.Resampling.BICUBIC),
                (left + col * cell, y),
            )
        cap.release()
    chart.save(out, quality=96, method=6)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for n in ("released", "rejected", "delivered", "out"):
        ap.add_argument(n, type=Path)
    args = ap.parse_args()
    sheet(
        (
            ("기존 배포", args.released),
            ("수정 중 시안", args.rejected),
            ("최종 수정", args.delivered),
        ),
        args.out,
    )
