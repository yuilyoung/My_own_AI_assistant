"""Encode the 157 individually rendered Chromium frames per actor from painted.py --bow-sequence."""

import argparse
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def font(size, bold=False):
    weight = "Bold" if bold else "Regular"
    return ImageFont.truetype(
        f"/usr/share/fonts/opentype/noto/NotoSansCJK-{weight}.ttc", size, index=1
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    actors = {"hana": "하나", "isol": "이솔", "seorin": "서린"}
    w, h = 1192, 682
    base = Image.new("RGB", (w, h), "#f6f4f0")
    heading = font(27, True)
    label = font(18, True)
    timestamp = font(16)
    ruler = ImageDraw.Draw(base)
    ruler.text((16, 48), "이전", font=label, fill="#4c5152")
    ruler.text((600, 48), "수정", font=label, fill="#006b62")
    args.output.parent.mkdir(exist_ok=True, parents=True)
    ffmpeg = subprocess.Popen(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pixel_format",
            "rgb24",
            "-video_size",
            f"{w}x{h}",
            "-framerate",
            "60",
            "-i",
            "pipe:0",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-threads",
            "3",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(args.output),
        ],
        stdin=subprocess.PIPE,
    )
    try:
        for actor, name in actors.items():
            backdrop = base.copy()
            labels = ImageDraw.Draw(backdrop)
            labels.text((16, 2), name + "의 인사", font=heading, fill="#172529")
            labels.text(
                (1176, 34),
                "동일한 무대 · 60fps",
                anchor="rs",
                font=timestamp,
                fill="#38494d",
            )
            for f in range(157):
                frame = backdrop.copy()
                for key, x in (("old", 16), ("new", 600)):
                    path = args.capture / key / actor / f"bow-{f:03}.png"
                    with Image.open(path) as shot:
                        if shot.size != (576, 576):
                            raise ValueError((path, shot.size))
                        frame.paste(shot.convert("RGB"), (x, 78))
                draw = ImageDraw.Draw(frame)
                draw.text(
                    (16, 677),
                    f"{f / 60:.2f}초",
                    anchor="ls",
                    font=timestamp,
                    fill="#465456",
                )
                ffmpeg.stdin.write(frame.tobytes())
    finally:
        ffmpeg.stdin.close()
        status = ffmpeg.wait()
    if status:
        raise RuntimeError(f"ffmpeg exited with {status}")


if __name__ == "__main__":
    main()
