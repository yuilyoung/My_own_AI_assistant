"""Mux photographed RGB film streams with the exact actor's Korean preview recording."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ACTORS = ("hana", "isol", "seorin", "doyun", "jihu", "hyeonu")
SPEECH = ("greeting", "intro", "dialogue")
SILENT = ("idle", "bow", "nod", "tilt", "wave", "point")


def sha256(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def publish(work, repo):
    pending = []
    written = []
    for actor in ACTORS:
        out = repo / "apps/web/src/cast-video" / actor
        out.mkdir(parents=True, exist_ok=True)
        for action in (*SPEECH, *SILENT):
            source = work / "video" / actor / (action + ".mp4")
            guides = work / "keys" / actor / action / "times.json"
            dest = out / (action + ".mp4")
            inference = work / "inference" / actor / (action + ".json")
            receipts = work / "published" / actor
            receipts.mkdir(exist_ok=True, parents=True)
            receipt = receipts / (action + ".json")
            if not all(path.is_file() for path in (source, guides, inference)):
                pending.append(f"{actor}/{action}")
                continue
            inferred = json.loads(inference.read_text())
            inputs = inferred["inputs"]
            clock = json.loads(guides.read_text())
            frame_ids = clock["frames"]
            hashes = [sha256(guides.parent / f"{frame:04d}.png") for frame in frame_ids]
            guide_hash = hashlib.sha256("".join(hashes).encode()).hexdigest()
            video_hash = sha256(source)
            if (
                guide_hash != inputs["guides_sha256"]
                or video_hash != inferred["video_sha256"]
            ):
                pending.append(f"{actor}/{action}")
                continue
            audio = None
            audio_hash = None
            if action in SPEECH:
                name = f"{actor}-{action}.mp3"
                audio = next(
                    m
                    for group in ("audio3d", "audio")
                    if (m := repo / "apps/web/src" / group / name).is_file()
                )
                audio_hash = sha256(audio)
                if clock.get("audio_sha256") != audio_hash:
                    pending.append(f"{actor}/{action} (recording changed)")
                    continue
            signature = {"guide": guide_hash, "video": video_hash, "audio": audio_hash}
            if (
                receipt.is_file()
                and dest.is_file()
                and json.loads(receipt.read_text())
                == {"inputs": signature, "output": sha256(dest)}
            ):
                continue
            with tempfile.NamedTemporaryFile(
                dir=out, suffix=".tmp", delete=False
            ) as tmp:
                filename = Path(tmp.name)
            try:
                if action in SPEECH:
                    subprocess.run(
                        [
                            "ffmpeg",
                            "-nostdin",
                            "-loglevel",
                            "error",
                            "-y",
                            "-i",
                            str(source),
                            "-i",
                            str(audio),
                            "-map",
                            "0:v:0",
                            "-map",
                            "1:a:0",
                            "-c:v",
                            "copy",
                            "-c:a",
                            "aac",
                            "-b:a",
                            "96k",
                            "-movflags",
                            "+faststart",
                            "-f",
                            "mp4",
                            str(filename),
                        ],
                        check=True,
                    )
                else:
                    shutil.copyfile(source, filename)
                os.replace(filename, dest)
                with tempfile.NamedTemporaryFile(
                    mode="w", dir=receipts, delete=False
                ) as handle:
                    json.dump({"inputs": signature, "output": sha256(dest)}, handle)
                os.replace(handle.name, receipt)
                written.append(f"{actor}/{action}")
            finally:
                filename.unlink(missing_ok=True)
        required = ["portrait.webp", "poster.webp"] + [
            action + ".mp4" for action in ["idle", *SPEECH]
        ]
        if all((out / file).is_file() for file in required):
            manifest = out / "manifest.json"
            data = json.dumps({"version": 1, "character": actor}, indent=2) + "\n"
            if not manifest.exists() or manifest.read_text() != data:
                manifest.write_text(data)
    print("Wrote", len(written), ", ".join(written))
    print("Pending", len(pending), ", ".join(pending))
    return pending


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--require-complete",
        action="store_true",
        help="Exit nonzero if any input fingerprint or film is missing",
    )
    parser.add_argument("work", type=Path)
    parser.add_argument("repo", type=Path)
    args = parser.parse_args()
    if publish(args.work, args.repo) and args.require_complete:
        raise SystemExit(1)
