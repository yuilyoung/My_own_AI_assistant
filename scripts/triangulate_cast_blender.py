"""Create the original constrained facial topology with Blender's CDT mesher."""

import json
import sys
from pathlib import Path

import numpy as np
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cast_faces import EYES, LIP_BOTTOM, LIP_TOP  # noqa: E402


def triangulate(points):
    # Unwrap the temples before triangulation. In a frontal photograph the
    # rear of the temple folds onto the cheek. UVs remain in image space.
    surface = points[:468]
    flat = surface[:, :2].copy()
    middle = (surface[234, 0] + surface[454, 0]) / 2
    side = (surface[:, 0] - middle) / ((surface[454, 0] - surface[234, 0]) / 2)
    flat[:, 0] += 0.85 * np.sign(side) * np.abs(side) ** 1.2 * surface[:, 2]

    # A closed mouth can have overlapping lip samples in an image. Open the
    # seam in parameter space, then enforce both rims as Blender CDT edges.
    x = flat[:, 0]
    up, lo = flat[LIP_TOP], flat[LIP_BOTTOM]
    seam = (np.interp(x, up[:, 0], up[:, 1]) + np.interp(x, lo[:, 0], lo[:, 1])) / 2
    half = (up[-1, 0] - up[0, 0]) / 2
    profile = np.clip(1 - ((x - up[0, 0] - half) / half) ** 2, 0, 1)
    dy = flat[:, 1] - seam
    gap = 0.02 * profile * np.exp(-np.abs(dy) / 0.035)
    movement = np.sign(dy) * gap
    movement[LIP_TOP], movement[LIP_BOTTOM] = -gap[LIP_TOP], gap[LIP_BOTTOM]
    flat[:, 1] += movement
    contours = [(LIP_TOP, LIP_BOTTOM)] + [(upper, lower) for upper, lower, _ in EYES.values()]
    edges = [
        pair for rim in contours for loop in rim for pair in zip(loop[:-1], loop[1:], strict=True)
    ]
    _, _, faces, origins, _, _ = delaunay_2d_cdt([Vector(p) for p in flat], edges, [], 0, 1e-8)
    if len(origins) != len(surface) or any(len(ids) != 1 for ids in origins):
        raise ValueError("Facial rings must form disjoint openings with no intersections")
    return [[origins[i][0] for i in tri] for tri in faces]


if __name__ == "__main__":
    src, dest = (Path(p) for p in sys.argv[sys.argv.index("--") + 1 :])
    result = json.loads(src.read_text())
    for actor in result.values():
        actor["triangles"] = triangulate(np.array(actor["points"]))
    dest.write_text(json.dumps(result, separators=(",", ":")) + "\n")
