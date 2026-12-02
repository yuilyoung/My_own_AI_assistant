"""Extract original photo landmarks for the 3D cast authoring pipeline.

Usage: python scripts/fit_cast_portraits.py /path/to/original-six-portrait-sheet.png
Offline authoring dependencies: mediapipe==0.10.21, Pillow, NumPy and Blender 4.3+.
The checked-in fit is sufficient for normal asset builds.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import mediapipe as mp
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets/cast3d"
NAMES = ("hana", "isol", "seorin", "doyun", "jihu", "hyeonu")


def extract(sheet_path):
    image = Image.open(sheet_path).convert("RGB")
    w, h = image.width // 3, image.height // 2
    ASSETS.joinpath("portraits").mkdir(parents=True, exist_ok=True)
    result = {}
    with mp.solutions.face_mesh.FaceMesh(
        static_image_mode=True,
        max_num_faces=1,
        refine_landmarks=True,
        min_detection_confidence=0.65,
    ) as estimator:
        for i, name in enumerate(NAMES):
            x, y = i % 3 * w, i // 3 * h
            tile = image.crop((x, y, x + w, y + h))
            tile.save(ASSETS / "portraits" / (name + ".jpg"), quality=95, subsampling=0)
            faces = estimator.process(np.asarray(tile)).multi_face_landmarks
            if not faces:
                raise ValueError(f"Face fit failed for {name}")
            points = np.array([(p.x, p.y, p.z) for p in faces[0].landmark])
            result[name] = {"points": points.round(6).tolist()}
    with tempfile.TemporaryDirectory(prefix="cast-landmarks-") as output:
        source = Path(output) / "landmarks.json"
        source.write_text(json.dumps(result))
        subprocess.run(
            [
                "blender",
                "-b",
                "--factory-startup",
                "--python-exit-code",
                "1",
                "-P",
                str(ROOT / "scripts/triangulate_cast_blender.py"),
                "--",
                str(source),
                str(ASSETS / "portrait-fit.json"),
            ],
            check=True,
        )


if __name__ == "__main__":
    extract(sys.argv[1])
