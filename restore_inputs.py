"""Restore selected actors' photographed and registered production inputs into a work directory."""

import argparse
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
ACTORS = ("hana", "isol", "seorin", "doyun", "jihu", "hyeonu")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inside(root, name):
    path = (root / name).resolve()
    if path == root or not path.is_relative_to(root):
        raise ValueError(f"Invalid input path: {name}")
    return path


def install(destination, name, entry, open_source):
    target = inside(destination, name)
    if target.exists():
        if digest(target) != entry["sha256"]:
            raise ValueError(f"Local copy differs: {target}")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as stream:
        temporary = Path(stream.name)
    try:
        with open_source() as source, temporary.open("wb") as out:
            shutil.copyfileobj(source, out)
        if (
            temporary.stat().st_size != entry["bytes"]
            or digest(temporary) != entry["sha256"]
        ):
            raise ValueError(f"Source checksum mismatch: {name}")
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def restore(root, destination, actors):
    manifest = json.loads((root / "source-manifest.json").read_text(encoding="utf-8"))
    for name, entry in manifest["common"].items():
        source = inside(root, name)
        install(destination, name, entry, lambda source=source: source.open("rb"))
    for actor in actors:
        group = manifest["actors"][actor]
        package = inside(root, group["package"])
        if digest(package) != group["sha256"]:
            raise ValueError(f"Package checksum mismatch: {package.name}")
        with ZipFile(package) as archive:
            for name, entry in group["files"].items():
                # Repeated identical source images have one payload, with both paths restored.
                member = entry.get("member", name)
                install(
                    destination, name, entry, lambda member=member: archive.open(member)
                )
        print(f"{actor}: {len(group['files'])} source files verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument(
        "--actor",
        choices=ACTORS,
        action="append",
        help="Repeat to select more than one",
    )
    args = parser.parse_args()
    restore(ROOT, args.work.resolve(), args.actor or ACTORS)
