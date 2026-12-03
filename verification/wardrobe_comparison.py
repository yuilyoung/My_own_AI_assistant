"""Compare the actual profile cards and the opening decoded idle frame for both wardrobe edits."""

import argparse
import io
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("before", type=Path, help="Previous apps/web/src/cast-video")
parser.add_argument("after", type=Path, help="Current apps/web/src/cast-video")
parser.add_argument("output", type=Path)
parser.add_argument(
    "--font", default="/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
)
args = parser.parse_args()
canvas = Image.new("RGB", (1200, 850), "#faf9f6")
draw = ImageDraw.Draw(canvas)
font = lambda size: ImageFont.truetype(args.font, size)
draw.text((28, 13), "하나와 서린의 새 옷", font=font(34), fill="#282428")
draw.text(
    (28, 67),
    "앱에 포함된 프로필 사진과 전신 대기 영상의 첫 프레임",
    font=font(21),
    fill="#555159",
)
for group, (actor, name) in enumerate([("hana", "하나"), ("seorin", "서린")]):
    for index, (folder, edition) in enumerate(
        [(args.before, "이전"), (args.after, "수정 후")]
    ):
        x = 26 + (group * 2 + index) * 290
        directory = folder / actor
        draw.text((x, 120), name + " · " + edition, font=font(23), fill="#282428")
        portrait = Image.open(directory / "portrait.webp").convert("RGB")
        card = Image.new(
            "RGB", (268, 189), portrait.getpixel((0, portrait.height // 2))
        )
        portrait = ImageOps.contain(portrait, card.size, Image.Resampling.LANCZOS)
        card.paste(
            portrait, ((268 - portrait.width) // 2, (189 - portrait.height) // 2)
        )
        canvas.paste(card, (x, 169))
        photo = subprocess.check_output(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-i",
                str(directory / "idle.mp4"),
                "-frames:v",
                "1",
                "-c:v",
                "png",
                "-threads",
                "1",
                "-f",
                "image2pipe",
                "-",
            ]
        )
        body = ImageOps.contain(
            Image.open(io.BytesIO(photo)).convert("RGB"),
            (268, 447),
            Image.Resampling.LANCZOS,
        )
        canvas.paste(body, (x + (268 - body.width) // 2, 374))
canvas.save(args.output, quality=92, method=6)
