"""Validate all staged 60 Hz portrait films, then install them in the browser app."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path

import numpy as np
from PIL import Image

ACTORS = ("hana", "isol", "seorin", "doyun", "jihu", "hyeonu")
SILENT = ("idle", "bow", "wave", "nod", "point", "tilt")
SPEECH = ("greeting", "intro", "dialogue")
FPS = 60


def check_film(path, speaking):
    media = json.loads(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)]
        )
    )
    streams = media["streams"]
    videos = [s for s in streams if s["codec_type"] == "video"]
    audio = [s for s in streams if s["codec_type"] == "audio"]
    if len(videos) != 1 or len(audio) != int(speaking):
        raise ValueError(f"{path}: unexpected stream count")
    v = videos[0]
    dims = v["width"], v["height"]
    if (
        v["codec_name"] != "h264"
        or v["pix_fmt"] != "yuv420p"
        or Fraction(v["avg_frame_rate"]) != FPS
        or Fraction(v["r_frame_rate"]) != FPS
        or dims != (384, 640)
        or int(v["nb_frames"]) < FPS
    ):
        raise ValueError(f"{path}: invalid video stream")
    if audio and (
        audio[0]["codec_name"] != "aac"
        or abs(float(audio[0]["duration"]) - float(v["duration"])) > 0.12
    ):
        raise ValueError(f"{path}: AAC or audio/video duration mismatch")


def install(work, repo, actors):
    web = repo / "apps/web/src/cast-video"
    if not web.is_dir():
        raise ValueError(f"Missing application data tree: {web}")
    with tempfile.TemporaryDirectory(prefix=".install-portrait-films-", dir=web) as tmp:
        staged = Path(tmp)
        for actor in actors:
            if not (web / actor / "portrait.webp").is_file():
                raise ValueError(f"Missing profile portrait for {actor}")
            output = staged / actor
            output.mkdir()
            reg = np.load(work / "registration" / actor / "body-front.npz")
            neutral = Image.fromarray(reg["image"][:, :, ::-1])
            neutral.save(output / "poster.webp", "WEBP", quality=94, method=6)
            for action in (*SILENT, *SPEECH):
                source = work / "video" / actor / f"{action}.mp4"
                check_film(source, action in SPEECH)
                evidence_dir = "arm-evidence" if action in ("wave", "point") else "measurements"
                measurement = json.loads(
                    (work / evidence_dir / actor / f"{action}.json").read_text()
                )
                if measurement["video_sha256"] != hashlib.sha256(source.read_bytes()).hexdigest():
                    raise ValueError(f"Unmatched render measurement: {source}")
                shutil.copyfile(source, output / source.name)
            (output / "manifest.json").write_text(
                json.dumps({"version": 1, "character": actor}, indent=2) + "\n"
            )
        for actor in actors:
            for source in (staged / actor).iterdir():
                os.replace(source, web / actor / source.name)
    print(
        f"Installed {len(actors) * (len(SPEECH) + len(SILENT))} films and {len(actors)} registered full-body posters."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("repo", type=Path)
    parser.add_argument("--actor", action="append", choices=ACTORS)
    args = parser.parse_args()
    install(args.work, args.repo, tuple(dict.fromkeys(args.actor or ACTORS)))
