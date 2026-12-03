"""Compare restored actor films to the release, with an optional decoded-frame digest."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

MANIFEST = Path(__file__).with_name("release-sha256.json")


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def decoded_video(path):
    command = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-i",
        str(path),
        "-map",
        "0:v:0",
        "-an",
        "-pix_fmt",
        "rgb24",
        "-threads",
        "1",
        "-f",
        "hash",
        "-hash",
        "sha256",
        "-",
    ]
    result = subprocess.check_output(command, text=True).strip()
    algorithm, digest = result.split("=", 1)
    if algorithm.lower() != "sha256" or len(digest) != 64:
        raise ValueError(f"Unexpected ffmpeg digest for {path}")
    return digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "video", type=Path, help="Directory containing actor subdirectories and films"
    )
    parser.add_argument("--actor", help="Verify one actor")
    parser.add_argument("--action", help="Verify one action")
    parser.add_argument(
        "--decode", action="store_true", help="Also compare native RGB24 frame bytes"
    )
    args = parser.parse_args()
    items = json.loads(MANIFEST.read_text())["films"]
    matches = 0
    for name, expected in sorted(items.items()):
        relative = Path(name)
        if args.actor and relative.parent.name != args.actor:
            continue
        if args.action and relative.stem != args.action:
            continue
        path = args.video / relative
        if checksum(path) != expected["sha256"]:
            raise SystemExit(f"Encoded file differs: {name}")
        if args.decode and decoded_video(path) != expected["rgb24_sha256"]:
            raise SystemExit(f"Decoded frames differ: {name}")
        matches += 1
    if not matches:
        parser.error("No matching actor/action in release manifest")
    print(f"{matches} release films verified")


if __name__ == "__main__":
    main()
