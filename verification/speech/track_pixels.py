"""Cross-check horizontal mouth drift using bidirectional optical flow on decoded pixels."""

import os

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
import hashlib
import json
import tempfile
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "cast-qa-matplotlib"))
import cv2
import mediapipe as mp
import numpy as np
from paths import HERE, WORK

cv2.setNumThreads(1)
ANCHORS = [33, 133, 362, 263, 168, 6, 4, 197]
IDS = ANCHORS + [61, 291]


def seed(gray, det):
    h, w = gray.shape
    x0, x1 = int(w * 0.245), int(w * 0.755)
    y0, y1 = 0, int(h * 0.435)
    roi = gray[y0:y1, x0:x1]
    rgba = cv2.cvtColor(cv2.resize(roi, None, fx=1.6, fy=1.6), cv2.COLOR_GRAY2RGB)
    hit = det.process(rgba)
    if not hit.multi_face_landmarks:
        return None
    lm = hit.multi_face_landmarks[0].landmark
    return np.float32([[x0 + lm[k].x * (x1 - x0), y0 + lm[k].y * (y1 - y0)] for k in IDS]).reshape(
        -1, 1, 2
    )


def track(path, mesh):
    cap = cv2.VideoCapture(str(path))
    prev = None
    points = None
    rec = []
    idx = 0
    shape = (9, 9)
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        if prev is not None:
            if points is None or idx % 7 == 0:
                points = seed(prev, mesh)
            if points is not None:
                nxt, s1, _ = cv2.calcOpticalFlowPyrLK(
                    prev, gray, points, None, winSize=shape, maxLevel=2
                )
                back, s2, _ = cv2.calcOpticalFlowPyrLK(
                    gray, prev, nxt, None, winSize=shape, maxLevel=2
                )
                ok2 = (
                    (s1[:, 0] > 0)
                    & (s2[:, 0] > 0)
                    & (np.linalg.norm(back[:, 0] - points[:, 0], axis=1) < 0.9)
                )
                good = ok2[:-2]
                if good.sum() >= 5 and ok2[-2:].all():
                    original = points[:, 0]
                    following = nxt[:, 0]
                    motion, _ = cv2.estimateAffinePartial2D(
                        original[:-2][good], following[:-2][good], method=cv2.LMEDS
                    )
                    if motion is not None:
                        expected = motion[:, :2] @ original[-2:].mean(axis=0) + motion[:, 2]
                        axis = following[3] - following[0]
                        res = float(
                            np.dot(following[-2:].mean(axis=0) - expected, axis)
                            / np.linalg.norm(axis)
                        )
                        rec.append((idx, res))
                points = nxt if ok2.all() else None
        prev = gray
        idx += 1
    cap.release()
    if not rec:
        return None
    y = np.array([v for k, v in rec])
    return {
        "encoded_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "valid_pairs": len(y),
        "available_pairs": idx - 1,
        "p95_abs_x_px": round(float(np.percentile(abs(y), 95)), 3),
        "maximum_abs_x_px": round(float(np.max(abs(y))), 3),
        "median_signed_x_px": round(float(np.median(y)), 3),
    }


def main():
    out = HERE / "pixel-tracking.json"
    data = json.loads(out.read_text()) if out.exists() else {}
    for p in sorted((WORK / "video").glob("*/*.mp4")):
        if p.stem not in ("dialogue", "greeting", "intro"):
            continue
        name = p.parent.name + "-" + p.stem
        digest = hashlib.sha256(p.read_bytes()).hexdigest()
        if data.get(name, {}).get("encoded_sha256") == digest:
            continue
        with mp.solutions.face_mesh.FaceMesh(
            static_image_mode=True,
            max_num_faces=1,
            refine_landmarks=True,
            min_detection_confidence=0.28,
        ) as mesh:
            res = track(p, mesh)
        if res:
            data[name] = res
            out.write_text(json.dumps(data, indent=2) + "\n")
            print(name, res["p95_abs_x_px"], res["valid_pairs"], flush=True)


if __name__ == "__main__":
    main()
