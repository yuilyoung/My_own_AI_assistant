"""Screen-space eye/hand traces for point onset; eye trajectories are small at this resolution."""

import json
import sys
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np

cv2.setNumThreads(1)
source, out = map(Path, sys.argv[1:3])
for n in sys.argv[3:] or ["hana", "doyun", "isol", "jihu", "seorin", "hyeonu"]:
    a = "point"
    p = source / n / (a + ".mp4")
    met = out / "metrics" / f"{n}-{a}.json"
    if not p.exists() or not met.exists():
        continue
    raw = json.loads(met.read_text())
    rows = [s for s in raw["samples"] if "nose" in s]
    v = cv2.VideoCapture(str(p))
    results = []
    with mp.solutions.face_mesh.FaceMesh(
        static_image_mode=True,
        max_num_faces=1,
        refine_landmarks=True,
        min_detection_confidence=0.32,
    ) as mesh:
        for f in range(min(50, raw["frames"])):
            ok, im = v.read()
            if not ok:
                raise RuntimeError(p)
            c = (
                np.array(
                    [
                        np.interp(f, [s["f"] for s in rows], [s["nose"][i] for s in rows])
                        for i in [0, 1]
                    ]
                )
                .round()
                .astype(int)
            )
            x0, y0 = np.clip(c - 63, [0, 0], [384 - 126, 640 - 126])
            scaled = cv2.resize(im[y0 : y0 + 126, x0 : x0 + 126], (320, 320))
            r = mesh.process(cv2.cvtColor(scaled, cv2.COLOR_BGR2RGB))
            if not r.multi_face_landmarks:
                continue
            lm = np.array(
                [[v.x * 126 + x0, v.y * 126 + y0] for v in r.multi_face_landmarks[0].landmark]
            )
            p1 = (lm[33] + lm[133]) * 0.5
            p2 = (lm[362] + lm[263]) * 0.5
            eye = (p1 + p2) * 0.5
            nose = lm[1]
            gaze = (lm[468] - p1 + lm[473] - p2) * 0.5
            b = lm[263] - lm[33]
            angle = np.arctan2(b[1], b[0]) * 180 / np.pi
            results.append(
                [
                    f,
                    *np.round(eye, 3),
                    *np.round(gaze, 3),
                    round(float(angle), 2),
                    round(float(nose[0] - eye[0]), 3),
                ]
            )
    v.release()
    (out / (n + "-" + a + "-gaze.json")).write_text(
        json.dumps(
            {
                "columns": [
                    "f",
                    "eye centre x",
                    "eye centre y",
                    "mean iris offset x (px)",
                    "mean iris offset y (px)",
                    "eye-to-eye line tilt (deg)",
                    "nose offset from eye center x (px)",
                ],
                "rows": results,
            },
            separators=(",", ":"),
        )
        + "\n"
    )
