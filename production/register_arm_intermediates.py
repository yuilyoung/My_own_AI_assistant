from pathlib import Path
import argparse
from detect import detect, mp

parser = argparse.ArgumentParser(
    description="Measure body and face joints in intermediate arm photographs."
)
parser.add_argument("work", type=Path)
root = parser.parse_args().work
with (
    mp.solutions.pose.Pose(
        static_image_mode=True,
        model_complexity=1,
        enable_segmentation=True,
        min_detection_confidence=0.38,
    ) as pose,
    mp.solutions.face_mesh.FaceMesh(
        static_image_mode=True, refine_landmarks=True, min_detection_confidence=0.28
    ) as face,
):
    for p in sorted((root / "refs").glob("*/*.png")):
        if p.stem not in ["mid-wave", "mid-point", "quarter-wave", "upper-wave"]:
            continue
        cache = root / "registration" / p.parent.name / (p.stem + ".npz")
        if not cache.exists():
            detect(p, cache, pose, face)
