"""Detect the 478 facial landmarks in each of one actor's canonical expression photos."""

import argparse
import json
from pathlib import Path

import mediapipe as mp
import numpy as np
from PIL import Image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    directory = parser.parse_args().directory
    result = {}
    with mp.solutions.face_mesh.FaceMesh(
        static_image_mode=True,
        max_num_faces=1,
        refine_landmarks=True,
        min_detection_confidence=0.45,
    ) as mesh:
        for name in ("front", "mouth", "blink", "smile"):
            image = directory / f"{name}.png"
            if not image.is_file():
                if name in ("mouth", "blink"):
                    raise ValueError(f"Missing {image}")
                continue
            with Image.open(image) as data:
                found = mesh.process(np.asarray(data.convert("RGB")))
            if not found.multi_face_landmarks:
                raise ValueError(f"No face in {image}")
            points = found.multi_face_landmarks[0].landmark
            if len(points) != 478:
                raise ValueError(f"Incomplete landmarks in {image}")
            result[name] = [[point.x, point.y, point.z] for point in points]
            print(name, len(points), flush=True)
    target = directory / "landmarks.json"
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(result, separators=(",", ":")) + "\n")
    temporary.replace(target)


if __name__ == "__main__":
    main()
