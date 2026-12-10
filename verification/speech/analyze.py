"""Measure encoded Korean dialogue and rest frames from image and audio streams independently."""

import argparse
import hashlib
import json
import math
import os
import sys
import tempfile
from fractions import Fraction
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "cast-qa-matplotlib"))
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
import cv2
import mediapipe as mp
import numpy as np
from paths import HERE, repository
from PIL import Image, ImageDraw
from scipy.ndimage import binary_erosion

ROOT = repository()
sys.path.insert(0, str(ROOT / "scripts"))
from verify_cast_films import check_speech, pcm, probe

cv2.setNumThreads(1)
ACTORS = ["hana", "isol", "seorin", "doyun", "jihu", "hyeonu"]
SPEECH = ["greeting", "intro", "dialogue"]


def quant(x, p):
    return float(np.nanpercentile(x, p)) if len(x) and np.isfinite(x).any() else float("nan")


def correlation(x, y):
    ok = np.isfinite(x) & np.isfinite(y)
    if np.sum(ok) < 12 or min(x[ok].std(), y[ok].std()) < 1e-6:
        return 0.0
    return float(np.corrcoef(x[ok], y[ok])[0, 1])


def canonical_ref(actor, action):
    folder = "audio" if actor in ("hana", "isol", "seorin") and action != "dialogue" else "audio3d"
    return ROOT / "apps/web/src" / folder / f"{actor}-{action}.mp3"


def extract(v, actor, mesh):
    cap = cv2.VideoCapture(str(v))
    if not cap.isOpened():
        raise ValueError("Unreadable movie " + str(v))
    frames = []
    pts = []
    faces = []
    # Wide enough to follow a full greeting bow. Reinitialize detection after each take.
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        h, w = frame.shape[:2]
        # Photo head stays centered in these locked cameras. Use a generous framing to include the deepest bow.
        x0, x1 = int(w * 0.245), int(w * 0.755)
        y0, y1 = 0, int(h * 0.435)
        roi = frame[y0:y1, x0:x1]
        rh, rw = roi.shape[:2]
        sample = cv2.resize(roi, (int(rw * 1.6), int(rh * 1.6)), interpolation=cv2.INTER_CUBIC)
        out = mesh.process(cv2.cvtColor(sample, cv2.COLOR_BGR2RGB))
        f = None
        if out.multi_face_landmarks:
            l = out.multi_face_landmarks[0].landmark
            f = np.float32([[x0 + p.x * rw, y0 + p.y * rh] for p in l])
        # Keep figure crop in BGR for an actual decoded-frame proof, never pass authored landmarks to evaluator.
        frames.append(frame)
        pts.append(f)
    cap.release()
    return frames, pts


def analyse(path, dest):
    actor = path.parent.name
    action = path.stem
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    dest.mkdir(parents=True, exist_ok=True)
    out = dest / f"{actor}-{action}.json"
    if out.exists() and json.loads(out.read_text()).get("encoded_sha256") == sha:
        return
    metadata = probe(path, "-show_streams", "-show_format")
    video = next(x for x in metadata["streams"] if x["codec_type"] == "video")
    fps = eval_rate(video["avg_frame_rate"])
    audio = pcm(path)
    stream = next(x for x in metadata["streams"] if x["codec_type"] == "audio")
    verify = check_speech(path, canonical_ref(actor, action), Fraction(stream["duration"]))
    with mp.solutions.face_mesh.FaceMesh(
        max_num_faces=1,
        static_image_mode=False,
        refine_landmarks=True,
        min_detection_confidence=0.28,
        min_tracking_confidence=0.45,
    ) as mesh:
        frames, pts = extract(path, actor, mesh)
    n = len(frames)
    if n < 8:
        raise ValueError(path)
    db = np.float32(
        [
            20
            * np.log10(
                1e-7
                + np.sqrt(
                    np.mean(
                        audio[
                            max(0, int((k - 0.2) * 4000 / fps)) : max(
                                1, min(len(audio), int((k + 1.2) * 4000 / fps))
                            )
                        ].astype("float64")
                        ** 2
                    )
                )
            )
            if k * 4000 / fps < len(audio)
            else -100
            for k in range(n)
        ]
    )
    db = np.nan_to_num(db, nan=-100)
    # Stable mask for comparing interior pauses rather than consonant transitions.
    q = quant(db, 88)
    silent = binary_erosion(db < max(-52, q - 31), iterations=2)
    voiced = db > max(-44, q - 15)
    lip = np.full(n, np.nan)
    dark = np.full(n, np.nan)
    drift = np.full(n, np.nan)
    eye = np.full(n, np.nan)
    idx = np.array([33, 133, 362, 263, 168, 6, 197, 5, 4], dtype=int)
    baseline = next((a for a in pts if a is not None), None)
    if baseline is None:
        raise ValueError("No decoded face found in " + str(path))
    eye_ref = np.linalg.norm(baseline[263] - baseline[33])
    corners0 = (baseline[61] + baseline[291]) * 0.5
    for i, land in enumerate(pts):
        if land is None:
            continue
        axis = land[263] - land[33]
        scale = np.linalg.norm(axis)
        if scale < 11:
            continue
        ex = axis / scale
        ey = np.array([-ex[1], ex[0]])
        # Landmark 13&14 are inner vermilion edges; positive gap is actual aperture.
        lip[i] = max(0, float(np.dot(land[14] - land[13], ey) / scale))
        eye[i] = scale
        mat, _ = cv2.estimateAffine2D(land[idx], baseline[idx], method=cv2.LMEDS)
        if mat is not None:
            center = (land[61] + land[291]) * 0.5
            drift[i] = (np.dot(mat[0, :2], center) + mat[0, 2] - corners0[0]) / eye_ref
        cen = (land[13] + land[14]) * 0.5
        mw = np.linalg.norm(land[291] - land[61])
        xs, ys = np.meshgrid(np.linspace(-0.27, 0.27, 24), np.linspace(-0.15, 0.19, 17))
        xy = cen[None, None, :] + mw * (xs[..., None] * ex + ys[..., None] * ey)
        pix = cv2.remap(
            frames[i],
            xy[:, :, 0].astype("float32"),
            xy[:, :, 1].astype("float32"),
            cv2.INTER_LINEAR,
        )
        cheek = land[[205, 425, 50, 280]].round().astype("int32")
        cheek = np.median(
            [
                np.mean(
                    frames[i][
                        np.clip(y, 0, frames[i].shape[0] - 1), np.clip(x, 0, frames[i].shape[1] - 1)
                    ]
                )
                for x, y in cheek
            ]
        )
        lum = cv2.cvtColor(pix, cv2.COLOR_BGR2GRAY)
        dark[i] = np.mean(lum < cheek * 0.49)
    valid = np.isfinite(lip)
    scores = np.full(n, np.nan)
    corrvec = np.clip((db - max(-55, q - 40)) / 35, 0, 1)
    # For tiny fullbody mouths FaceMesh can lose subpixel gap. Also measure normalized central dark cavity in actual pixels.
    # Select the channel without using audio: prefer landmark aperture when pixel aperture is clearly resolved, otherwise cavity.
    channel = "landmark_gap"
    if not np.isfinite(lip).any() or quant(lip, 90) - quant(lip, 10) < 0.012:
        channel = "dark_cavity"
        scores = dark.copy()
    else:
        scores = lip.copy()
    lags = np.arange(-5, 6)

    def offset_r(k):
        if k > 0:
            return correlation(scores[k:], corrvec[:-k])
        if k < 0:
            return correlation(scores[:k], corrvec[-k:])
        return correlation(scores, corrvec)

    cc = np.array([offset_r(k) for k in lags])
    best = int(lags[cc.argmax()])
    gaprange = max(1e-6, quant(scores, 90) - quant(scores, 10))
    base = quant(scores[silent & valid], 50)
    valid_rest = silent & valid
    valid_voice = voiced & valid
    high_rest = (scores > (base + 0.55 * gaprange)) & valid_rest
    spans = []
    j = 0
    while j < n:
        if high_rest[j]:
            end = j + 1
            while end < n and high_rest[end]:
                end += 1
            if end - j >= 3:
                spans.append([round(j / fps, 3), round(end / fps, 3)])
            j = end
        else:
            j += 1

    def median(a, mask):
        return quant(a[mask], 50)

    metrics = {
        "actor": actor,
        "take": action,
        "encoded_sha256": sha,
        "fps": fps,
        "frames": n,
        "duration_s": round(n / fps, 3),
        **verify,
        "coverage": float(valid.mean()),
        "n_voiced": int(valid_voice.sum()),
        "n_interior_pause": int(valid_rest.sum()),
        "lip_channel": channel,
        "gap_voiced": median(lip, valid_voice),
        "gap_pause": median(lip, valid_rest),
        "p90_p10_gap": quant(lip, 90) - quant(lip, 10),
        "dark_voiced": median(dark, valid_voice),
        "dark_pause": median(dark, valid_rest),
        "lip_energy_correlation_0": float(cc[5]),
        "gap_energy_correlation_0": correlation(lip, corrvec),
        "cavity_energy_correlation_0": correlation(dark, corrvec),
        "peak_lip_energy_correlation": float(cc.max()),
        "visual_lag_ms": round(1000 * best / fps, 1),
        "rough_lag_available": bool(cc.max() > 0.22 and min(cc) < cc.max() - 0.06),
        "pause_fraction_high": float(high_rest.sum() / max(1, valid_rest.sum())),
        "sustained_rest_open_s": spans,
        "rigid_lateral_p95_minus_p5_eye_width": quant(drift, 95) - quant(drift, 5),
        "adjacent_lateral_p95_px": quant(abs(np.diff(drift)) * eye_ref, 95),
        "adjacent_lateral_max_px": quant(abs(np.diff(drift)) * eye_ref, 100),
        "interocular_px": float(eye_ref),
    }
    for k, v in list(metrics.items()):
        if isinstance(v, float):
            metrics[k] = round(v, 4) if math.isfinite(v) else None

    # Select and label actual AAC quiet/voiced extremes, plus the largest stabilized lateral excursion.
    def among(arr, mask, method):
        ids = np.flatnonzero(mask & np.isfinite(arr))
        return int(ids[method(arr[ids])]) if len(ids) else 0

    ids = [
        among(scores, valid_rest, np.argmin),
        among(scores, valid_voice, np.argmax),
        among(drift, valid, np.nanargmin),
        among(drift, valid, np.nanargmax),
    ]
    sheet = Image.new("RGB", (800, 205), "#f8f8f8")
    draw = ImageDraw.Draw(sheet)
    for j, (i, label) in enumerate(
        zip(ids, ("Quiet", "Voiced", "Left residual", "Right residual"))
    ):
        lm = pts[i]
        f = frames[i]
        if lm is None:
            continue
        minx, maxx = lm[:, 0].min(), lm[:, 0].max()
        miny, maxy = lm[:, 1].min(), lm[:, 1].max()
        radius = max(maxx - minx, maxy - miny) * 0.75
        cx = (minx + maxx) * 0.5
        cy = (miny + maxy) * 0.5
        tile = (
            Image.fromarray(cv2.cvtColor(f, cv2.COLOR_BGR2RGB))
            .crop((int(cx - radius), int(cy - radius), int(cx + radius), int(cy + radius)))
            .resize((178, 178), Image.Resampling.LANCZOS)
        )
        sheet.paste(tile, (j * 200, 0))
        draw.text((j * 200 + 3, 181), f"{label} {i / fps:.2f}s", fill="#242735")
    sheet.save(dest / f"{actor}-{action}.jpg", quality=90)
    np.savez_compressed(
        dest / f"{actor}-{action}.npz",
        db=db,
        landmark_gap=lip,
        dark_cavity=dark,
        rigid_sideways=drift,
        eye=eye,
        interior_pause=silent,
        voice=voiced,
    )
    out.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
    print(
        actor,
        action,
        "coverage",
        metrics["coverage"],
        "aperture+",
        metrics["gap_voiced"],
        metrics["gap_pause"],
        "r",
        metrics["lip_energy_correlation_0"],
        "delay",
        metrics["visual_lag_ms"],
        "px",
        metrics["adjacent_lateral_p95_px"],
        flush=True,
    )


def eval_rate(rate):
    a, b = rate.split("/")
    return float(a) / float(b)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("movie", type=Path, nargs="+")
    p.add_argument("--out", type=Path, default=HERE / "measured")
    args = p.parse_args()
    for path in args.movie:
        analyse(path, args.out)
