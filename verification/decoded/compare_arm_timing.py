"""Build an A/B strip from two release directories at common exposure times."""

import argparse
from pathlib import Path

import cv2
from PIL import Image, ImageDraw, ImageFont


def make_strip(before, after, output):
    # Each timestamp is a whole frame on both 30 Hz and 60 Hz timelines.
    timestamps = [frame / 30 for frame in (12, 19, 24, 28, 33, 41, 50, 67)]
    cell_w, cell_h = 175, 190
    label, header = 118, 65
    width = label + len(timestamps) * cell_w
    sheet = Image.new("RGB", (width, header + 4 * cell_h + 14), "#171a22")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype("DejaVuSans.ttf", 15)
    title = ImageFont.truetype("DejaVuSans.ttf", 22)
    draw.text((11, 8), "Arm and cuff / matched camera, elapsed time and crop", font=title)
    for col, time in enumerate(timestamps):
        draw.text((label + col * cell_w + 5, 39), f"{time:.2f} s", font=font, fill="#d9d8ed")
    for actor_row, (actor, action) in enumerate((("isol", "wave"), ("seorin", "point"))):
        for variant, release in enumerate((before, after)):
            cap = cv2.VideoCapture(str(release / actor / f"{action}.mp4"))
            try:
                fps = cap.get(cv2.CAP_PROP_FPS)
                y = header + (actor_row * 2 + variant) * cell_h
                caption = f"{actor.title()}\n{action}\n{fps:g} fps"
                draw.multiline_text((9, y + 48), caption, font=font, spacing=5)
                for col, time in enumerate(timestamps):
                    cap.set(cv2.CAP_PROP_POS_FRAMES, round(time * fps))
                    ok, frame = cap.read()
                    if not ok:
                        raise ValueError(f"Missing {actor}/{action} frame at {time} seconds")
                    im = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                    image = im.crop((0, 94, 232, 340)).resize(
                        (cell_w - 2, cell_h - 2), Image.Resampling.LANCZOS
                    )
                    sheet.paste(image, (label + col * cell_w, y))
            finally:
                cap.release()
    sheet.save(output, quality=94, method=5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    make_strip(args.before, args.after, args.output)
