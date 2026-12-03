"""Analyze independently decoded 384x640 H.264 plates for the before/after audit."""

import argparse
import hashlib
import json
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np

cv2.setNumThreads(1)
p = argparse.ArgumentParser()
p.add_argument("root", type=Path)
p.add_argument("out", type=Path)
p.add_argument("actors", nargs="*", default=[])
ar = p.parse_args()
ar.out.mkdir(parents=True, exist_ok=True)


def num(x):
    return round(float(x), 3) if np.isfinite(x) else None


def dist(a, b):
    return float(np.linalg.norm(a - b))


def percentile(arr, q, default=0):
    return np.percentile(arr, q) if np.size(arr) else default


def face_measure(im, pe, by, mesh):
    x, y = pe
    rad = 77
    x0, y0 = max(0, round(x - rad)), max(0, round(y - rad))
    patch = im[y0 : min(640, round(y + rad)), x0 : min(384, round(x + rad))]
    h, w = patch.shape[:2]
    result = mesh.process(cv2.cvtColor(cv2.resize(patch, (240, 240)), cv2.COLOR_BGR2RGB))
    if not result.multi_face_landmarks:
        return {}
    f = np.array([(x0 + l.x * w, y0 + l.y * h) for l in result.multi_face_landmarks[0].landmark])
    keep = np.array(
        [
            10,
            338,
            297,
            332,
            284,
            251,
            389,
            356,
            454,
            323,
            361,
            288,
            397,
            365,
            379,
            378,
            400,
            377,
            152,
            148,
            176,
            149,
            150,
            136,
            172,
            58,
            132,
            93,
            234,
            127,
            162,
            21,
            54,
            103,
            67,
            109,
        ]
    )
    facemask = np.zeros(im.shape[:2], np.uint8)
    cv2.fillConvexPoly(facemask, np.round(f[keep]).astype("int32"), 255)
    facemask = cv2.erode(facemask, np.ones((5, 5), np.uint8))
    gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype("float32")
    hi = np.abs(cv2.Laplacian(gray, cv2.CV_32F))[facemask > 0]
    if not len(hi):
        return {}
    return {
        "face_wh": [num(dist(f[234], f[454])), num(dist(f[10], f[152]))],
        "eye_span": num(dist(f[33], f[263])),
        "eye_mouth": num(dist((f[33] + f[263]) / 2, (f[13] + f[14]) / 2)),
        "mouth_width": num(dist(f[61], f[291])),
        "mouth_open": num(dist(f[13], f[14])),
        "chin_xy": np.round(f[152], 2).tolist(),
        "face_detail_q90": num(percentile(hi, 90)),
    }


def sleeve(im, pts):
    _sh, _el, wr, tip = pts[[12, 14, 16, 20]]
    center = wr * 0.30 + tip * 0.70
    x, y = np.round(center).astype(int)
    rad = 29
    patch = im[max(0, y - rad) : min(y + rad + 1, 640), max(0, x - rad) : min(x + rad + 1, 384)]
    if patch.size == 0:
        return {}
    Y, Cr, Cb = cv2.split(cv2.cvtColor(patch, cv2.COLOR_BGR2YCrCb))
    H, S, _V = cv2.split(cv2.cvtColor(patch, cv2.COLOR_BGR2HSV))
    skin = (
        (Cr >= 134)
        & (Cr <= 176)
        & (Cb >= 79)
        & (Cb <= 136)
        & ((H < 24) | (H > 171))
        & (S > 19)
        & (Y > 40)
    ).astype("uint8")
    _, _lab, stats, cent = cv2.connectedComponentsWithStats(skin)
    valid = [
        i
        for i in range(1, len(stats))
        if stats[i, cv2.CC_STAT_AREA] > 8 and np.linalg.norm(cent[i] - [rad, rad]) < 24
    ]
    idx = max(valid, key=lambda i: stats[i, cv2.CC_STAT_AREA], default=0)
    if not idx:
        return {"skin_area": 0}
    return {
        "skin_area": int(stats[idx, cv2.CC_STAT_AREA]),
        "skin_bbox": stats[idx, :4].tolist(),
        "skin_center": np.round(cent[idx] + [x - rad, y - rad], 1).tolist(),
    }


def mask_bg(im):
    a = im.astype("float32")
    bg = np.median(np.concatenate([a[:, 1:13], a[:, -14:-2]], axis=1), axis=1)
    d = np.mean(abs(a - bg[:, None]), axis=2)
    m = (d > 23).astype("uint8")
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    _h, _w = m.shape
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m)
    return (
        lab == 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA]) if n > 1 else np.zeros_like(m, dtype=bool)
    )


def sample(im, f, pose, mesh):
    h, w = im.shape[:2]
    rgb = cv2.cvtColor(im, cv2.COLOR_BGR2RGB)
    r = pose.process(rgb)
    d = {"f": f}
    if not r.pose_landmarks:
        return d
    pts = np.array([(l.x * w, l.y * h) for l in r.pose_landmarks.landmark])
    pe = pts[[7, 8]].mean(0)
    sym = pts[[11, 12]].mean(0)
    hip = pts[[23, 24]].mean(0)
    head_radius = dist(pts[7], pts[8])
    d.update(face_measure(im, pe, head_radius, mesh))
    d.update(
        {
            "nose": np.round(pts[0], 2).tolist(),
            "shoulder": np.round(sym, 2).tolist(),
            "shoulder_width": num(dist(pts[11], pts[12])),
            "hip": np.round(hip, 2).tolist(),
            "wrist": np.round(pts[16], 2).tolist(),
            "elbow": np.round(pts[14], 2).tolist(),
            "index": np.round(pts[20], 2).tolist(),
            "ankles_y": np.round(pts[[27, 28], 1], 2).tolist(),
        }
    )
    d.update(sleeve(im, pts))
    m = mask_bg(im)
    ys, _xs = np.where(m)
    if len(ys):
        xx, _yy = round(pe[0]), round(pe[1])
        head_only = np.where(m[:, max(0, xx - 32) : min(w, xx + 32)].any(axis=1))[0]
        top = int(head_only[0]) if len(head_only) else int(ys.min())
        ro = m[max(0, top) : min(h, top + 75), max(0, xx - 42) : min(w, xx + 43)]
        full_gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype("float32")
        det = np.abs(cv2.Laplacian(full_gray, cv2.CV_32F))
        det = det[max(0, top) : min(h, top + 75), max(0, xx - 42) : min(w, xx + 43)]
        d["head_top"] = top
        d["silhouette_bottom"] = int(ys.max())
        d["head_detail_q90"] = num(
            percentile(det[cv2.erode(ro.astype("uint8"), np.ones((3, 3), np.uint8)) > 0], 90)
        )
        d["head_xy_ranges"] = [
            int(m[min(h - 1, top + z), max(0, xx - 40) : min(w, xx + 40)].sum())
            for z in (12, 25, 40)
        ]
        d["silhouette_rows"] = {
            str(y): int(np.sum(m[y])) for y in (260, 300, 340, 375, 410, 450, 515, 580)
        }
    # Sobel-like jumps continuing for >half of vertically blank margin: studio plate panel.
    by = np.median(im[50:530].astype("float32"), axis=2)
    mj = np.quantile(np.abs(np.diff(by, axis=1)), 0.45, axis=0)
    d["margin_step"] = num(max(mj[8:55].max(), mj[-55:-8].max()))
    return d


for n in ar.actors or ["hana", "doyun", "isol", "jihu", "seorin", "hyeonu"]:
    for action in (
        "bow",
        "wave",
        "point",
        "dialogue",
        "idle",
        "greeting",
        "intro",
        "nod",
        "tilt",
    ):
        path = ar.root / n / (action + ".mp4")
        dpath = ar.out / f"{n}-{action}.json"
        if not path.exists():
            continue
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        if dpath.exists() and json.loads(dpath.read_text()).get("sha256") == sha:
            continue
        cap = cv2.VideoCapture(str(path))
        count = round(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        frames = set(range(0, count, 6)) | {count - 1}
        frames |= (
            {
                9,
                10,
                12,
                14,
                15,
                16,
                17,
                18,
                19,
                20,
                21,
                22,
                23,
                24,
                26,
                28,
                30,
                32,
                38,
                42,
                53,
                58,
                60,
                61,
                62,
                63,
                65,
                67,
                72,
            }
            if action in ("wave", "point", "bow", "greeting")
            else {10, 18, 24, 31, 43, 49, 66, 71, 92, 97}
        )
        rows = []
        with (
            mp.solutions.pose.Pose(
                static_image_mode=True,
                model_complexity=1,
                min_detection_confidence=0.35,
            ) as pose,
            mp.solutions.face_mesh.FaceMesh(
                static_image_mode=True,
                max_num_faces=1,
                refine_landmarks=True,
                min_detection_confidence=0.34,
            ) as mesh,
        ):
            for f in range(count):
                ret = cap.grab()
                if f in frames and ret:
                    ok, img = cap.retrieve()
                    if ok:
                        rows.append(sample(img, f, pose, mesh))
        cap.release()
        dpath.write_text(
            json.dumps(
                {
                    "actor": n,
                    "action": action,
                    "sha256": sha,
                    "frames": count,
                    "fps": fps,
                    "samples": rows,
                },
                ensure_ascii=False,
                separators=(",", ":"),
            )
            + "\n"
        )
        print(n, action, len(rows), flush=True)
