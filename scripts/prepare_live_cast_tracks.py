"""Verify lip anchors against the encoded silent films and export browser playback tracks.

Use OpenCV (opencv-python-headless) and NumPy on the authoring machine:
  python scripts/prepare_live_cast_tracks.py <source directory containing live-tracks and video>
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

WEB = Path(__file__).resolve().parents[1] / "apps/web/src"


def verify_track(video, data, base, box):
    import cv2

    x, y, w, h = (box[key] for key in ("x", "y", "w", "h"))
    # Three partially overlapping independent templates spanning the two lip corners and philtrum.
    centers = [(int(x + w * frac), int(y + h * 0.56)) for frac in (0.35, 0.5, 0.65)]
    capture = cv2.VideoCapture(str(video))
    frames = data["frames"]
    residuals = []
    quality = []
    output = []
    try:
        if abs(capture.get(cv2.CAP_PROP_FPS) - data["fps"]) > 0.01:
            raise ValueError(f"Tracking and movie frame rates differ in {video}")
        for source in frames:
            ok, image = capture.read()
            if not ok or image.shape[:2] != (640, 384):
                raise ValueError(f"Missing a 384×640 video frame in {video}")
            # Store the SVG affine order a,b,c,d,e,f and test those exact rounded coefficients.
            matrix = np.asarray(source).round(5)
            output.append(matrix.T.reshape(-1).tolist())
            normalized = cv2.warpAffine(
                cv2.cvtColor(image, cv2.COLOR_BGR2GRAY),
                matrix,
                (384, 640),
                flags=cv2.WARP_INVERSE_MAP | cv2.INTER_LINEAR,
            )
            for cx, cy in centers:
                patch = base[cy - 5 : cy + 6, cx - 5 : cx + 6]
                window = normalized[cy - 9 : cy + 10, cx - 9 : cx + 10]
                scores = cv2.matchTemplate(window, patch, cv2.TM_CCOEFF_NORMED)
                _, score, _, loc = cv2.minMaxLoc(scores)
                residuals.append(float(np.hypot(loc[0] - 4, loc[1] - 4)))
                quality.append(score)
        if capture.read()[0]:
            raise ValueError(f"No lip anchor for the final frame in {video}")
    finally:
        capture.release()
    worst = max(residuals)
    if worst > 2 or min(quality) < 0.75:
        raise ValueError(f"Review {video}: anchor residual {worst:.2f}px, score {min(quality):.3f}")
    print(
        f"{video.parent.name}/{video.stem}: {len(frames)} frames, max {worst:.2f}px, "
        f"min correlation {min(quality):.3f}"
    )
    return {
        "fps": data["fps"],
        "sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
        "frames": output,
    }


def main():
    import cv2

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", type=Path)
    parser.add_argument("--web", type=Path, default=WEB, help="app src containing cast-live")
    parser.add_argument("--out", type=Path, help="defaults to WEB/cast-live/tracks.json")
    args = parser.parse_args()
    layout = json.loads((args.web / "cast-live/layout.json").read_text())
    result = {}
    for actor, box in layout.items():
        base = cv2.imread(str(args.web / "cast-live" / actor / "body.webp"), cv2.IMREAD_GRAYSCALE)
        result[actor] = {}
        for motion in ("idle", "nod", "tilt"):
            data = json.loads((args.sources / "live-tracks" / f"{actor}-{motion}.json").read_text())
            result[actor][motion] = verify_track(
                args.sources / "video" / actor / f"{motion}.mp4", data, base, box
            )
    (args.out or args.web / "cast-live/tracks.json").write_text(
        json.dumps(result, separators=(",", ":")) + "\n"
    )


if __name__ == "__main__":
    main()
