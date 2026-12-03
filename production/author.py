"""Animate registered full-length photographic poses on a common, grounded stage."""

import argparse
import hashlib
import os
import tempfile
import json
import math
import subprocess
from pathlib import Path

import cv2
import numpy as np
from scipy.spatial import Delaunay

cv2.setNumThreads(1)
SIZE = (384, 640)
W, H = SIZE
ACTORS = ["hana", "isol", "seorin", "doyun", "jihu", "hyeonu"]
FACE = [10, 152, 234, 454, 168, 1, 33, 263, 61, 291, 127, 356]
POSE = [
    11,
    12,
    13,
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
    25,
    26,
    27,
    28,
    29,
    30,
    31,
    32,
]


def smooth(x):
    x = float(np.clip(x, 0, 1))
    return x * x * (3 - 2 * x)


def pulse(t, a, b, c, d):
    return smooth((t - a) / (b - a)) * (1 - smooth((t - c) / (d - c)))


def read_plate(folder, name):
    path = folder / (name + ".npz")
    if not path.is_file():
        raise FileNotFoundError(f"Missing measured photographic pose: {path}")
    data = np.load(path)
    return {key: data[key] for key in data.files}


def landmarks(plate):
    j = plate["joints"]
    alpha = plate["alpha"]
    face = plate["face"]
    pts, tags = [], []

    def add(tag, point):
        pts.append(point)
        tags.append(tag)

    # All border anchors are stationary. Isolate the person before deforming the plate.
    for x in (0, W - 1):
        for y in [0, H // 4, H // 2, 3 * H // 4, H - 1]:
            add("fixed", (x, y))
    for y in [0, H - 1]:
        add("fixed", (W / 2, y))
    for k in POSE:
        add("joint" + str(k), j[k])
    for k in FACE:
        if len(face):
            add("face", face[k])
    ys, xs = np.where(alpha > 135)
    top = float(ys.min())
    chin = float(face[152, 1] if len(face) else j[0, 1] + 15)
    shoulder = float(j[[11, 12], 1].mean())
    hip = float(j[[23, 24], 1].mean())
    ankle = float(j[[27, 28], 1].mean())
    levels = [
        (top + 0.8, "crown"),
        (top + (chin - top) * 0.25, "hair"),
        (top + (chin - top) * 0.68, "hair"),
        (shoulder, "shoulder"),
        (shoulder + (hip - shoulder) * 0.4, "torso"),
        (shoulder + (hip - shoulder) * 0.75, "arm"),
        (hip, "hips"),
        (hip + (ankle - hip) * 0.23, "hand"),
        (hip + (ankle - hip) * 0.58, "leg"),
        (hip + (ankle - hip) * 0.89, "leg"),
        (float(ys.max()) - 3, "foot"),
    ]
    for height, tag in levels:
        row = int(np.clip(round(height), 0, H - 1))
        x = np.flatnonzero(alpha[row] > 100)
        if len(x):
            lo, hi = x[0], x[-1]
        else:
            lo, hi = j[[11, 12], 0].mean() - 3, j[[11, 12], 0].mean() + 3
        for edge in (lo, hi):
            add(tag, (edge, row))
    return np.array(pts, np.float32), np.array(tags)


def clean_back(plate):
    image = plate["image"]
    alpha = plate["alpha"]
    mask = cv2.dilate((alpha > 25).astype(np.uint8), np.ones((11, 11), np.uint8))
    bg = image.copy()
    xgrid = np.arange(W)
    for y in range(H):
        free = xgrid[mask[y] == 0]
        if free.size > 5:
            for c in range(3):
                bg[y, :, c] = np.interp(xgrid, free, image[y, free, c])
    return cv2.GaussianBlur(bg, (0, 0), 2.4)


def blur_alpha(alpha):
    # Recover flyaway edges but do not carry the source backdrop through the movement.
    soft = np.clip((alpha.astype(np.float32) - 28) / 193, 0, 1)
    return cv2.GaussianBlur(soft, (3, 3), 0.42)


def transform_map(source, dest, triangles):
    # Inverse affine maps within an anatomical common triangulation. A fixed grid
    # topology on both plates prevents boundary swaps while limbs pass the torso.
    out = np.zeros((H, W, 2), np.float32)
    for tri in triangles:
        target = dest[tri]
        origin = source[tri]
        x, y, w, h = cv2.boundingRect(target)
        right = min(W, x + w)
        bottom = min(H, y + h)
        x = max(0, x)
        y = max(0, y)
        if min(right - x, bottom - y) < 1:
            continue
        local = target - np.array([x, y], np.float32)
        transform = cv2.getAffineTransform(local.astype(np.float32), origin)
        width = right - x
        height = bottom - y
        mask = np.zeros((height, width), np.uint8)
        cv2.fillConvexPoly(mask, np.rint(local * 16).astype(np.int32), 1, shift=4)
        sy, sx = np.nonzero(mask)
        out[y + sy, x + sx, 0] = (
            sx * transform[0, 0] + sy * transform[0, 1] + transform[0, 2]
        )
        out[y + sy, x + sx, 1] = (
            sx * transform[1, 0] + sy * transform[1, 1] + transform[1, 2]
        )
    return out


def apply_map(im, coords):
    return cv2.remap(
        im, coords, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101
    )


def decode_envelope(audio):
    raw = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(audio),
            "-ac",
            "1",
            "-ar",
            "16000",
            "-f",
            "s16le",
            "-",
        ]
    )
    return np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768


class Take:
    def __init__(self, actor, action, work, study, repo):
        from photo_expressions import ExpressionRig

        self.action = action
        self.actor = actor
        self.repo = repo
        self.gesture = None
        if action in ("greeting", "bow", "point", "wave"):
            from gesture_take import Gesture

            self.gesture = Gesture(work, study, actor, action)
        self.base = read_plate(work / "registration" / actor, "body-front")
        pose_name = (
            "bow"
            if action in ("greeting", "bow")
            else action
            if action in ("wave", "point")
            else None
        )
        self.other = (
            read_plate(work / "registration" / actor, pose_name) if pose_name else None
        )
        self.points, self.tags = landmarks(self.base)
        self.expression = ExpressionRig(
            study, actor, self.base["image"], self.base["face"]
        )
        self.alpha = blur_alpha(self.base["alpha"])
        self.background = clean_back(self.base)
        self.yrow = np.arange(H, dtype=np.float32)[:, None]
        # Keep one anatomical anchor when two measures hit the same pixel.
        keep = []
        for i, point in enumerate(self.points):
            if all(np.linalg.norm(point - self.points[k]) > 1.3 for k in keep):
                keep.append(i)
        self.keep = keep
        self.tris = Delaunay(self.points[keep]).simplices
        self.phase = ACTORS.index(actor) * 0.62
        self.spoken = action in ("greeting", "intro", "dialogue")
        self.audio = None
        self.timing = None
        self.samples = None
        if self.spoken:
            key = f"{actor}-{action}"
            for group in ("audio3d", "audio"):
                path = repo / "apps/web/src" / group / (key + ".mp3")
                if path.is_file():
                    self.audio = path
                    break
            self.samples = decode_envelope(self.audio)
            self.duration = len(self.samples) / 16000
            self.timing = json.loads(
                (repo / "apps/web/src/audio3d/korean-syllables.json").read_text()
            )[key]
        else:
            self.duration = {
                "idle": 4.8,
                "bow": 2.75,
                "wave": 3.23 if actor == "hana" else 2.9,
                "point": 2.8,
                "tilt": 2.6,
                "nod": 2.3,
            }[action]

    def mouth(self, t):
        if not self.spoken:
            return 0.0, 0.0
        cue = self.timing
        ms = t * 1000
        starts = cue["start"]
        ends = cue["end"]
        i = np.searchsorted(starts, ms, side="right") - 1
        if i < 0 or ms > ends[i]:
            return 0.0, 0.0
        char = ord(cue["text"][i]) - 0xAC00
        vowel = (char // 28) % 21 if char >= 0 else 0
        phoneme = (ms - starts[i]) / max(1, ends[i] - starts[i])
        shape = 0.32 + 0.68 * math.sin(math.pi * phoneme) ** 0.7
        k = int(t * 16000)
        piece = self.samples[max(0, k - 320) : k + 320]
        energy = np.sqrt(np.mean(piece * piece)) if len(piece) else 0
        aperture = (
            shape
            * np.clip((energy - 0.003) / 0.055, 0, 1)
            * (0.82 if vowel in [0, 2, 4, 6, 9, 14] else 0.56)
        )
        roundness = 0.74 if vowel in [8, 9, 10, 11, 12, 13, 14, 15, 16, 17] else 0.15
        return float(aperture), roundness

    def motion(self, t):
        action = self.action
        a = self.base["joints"]
        face = self.base["face"]
        phase = self.phase
        y = self.points[:, 1]
        center = a[[11, 12], 0].mean()
        collar = a[[11, 12], 1].mean()
        pelvis = a[[23, 24], 1].mean()
        knee = a[[25, 26], 1].mean()
        headness = np.clip((collar + 4 - y) / 32, 0, 1)
        upper = np.clip((knee - y) / (knee - collar), 0, 1)
        balance = np.clip((knee - y) / (knee - pelvis), 0, 1)
        d = self.points.copy()
        # Continuous pelvis/shoulder counterbalance plus a delayed head response,
        # with each character's own breath phase. Both soles stay on their marks.
        # Idle includes a complete breathing/weight cycle to close the loop.
        cycle = (
            2 * math.pi * t / (self.duration - 1 / 30) if action == "idle" else t * 1.25
        )
        env = (
            1.0
            if action == "idle"
            else pulse(t, 0, 0.32, max(0.4, self.duration - 0.45), self.duration)
        )
        breathing = (math.sin(cycle + phase) - math.sin(phase)) * env
        shifting = (math.sin(cycle + phase * 0.45) - math.sin(phase * 0.45)) * env
        d[:, 0] += (0.9 * balance + 1.55 * upper) * shifting
        d[:, 1] -= (1.9 * upper + 0.45 * headness) * breathing
        d[:, 0] += (self.points[:, 0] - center) * 0.009 * upper * breathing
        # A phrase ends with a small nod or tilt. Pivot at the atlanto-occipital
        # joint; carry the torso separately about the pelvis rather than scaling the neck.
        nod = tilt = 0.0
        if action == "nod":
            nod = pulse(t, 0.18, 0.57, 0.65, 1.04) + 0.65 * pulse(
                t, 1.11, 1.44, 1.51, 1.94
            )
        if action == "tilt":
            tilt = pulse(t, 0.12, 0.79, 1.26, 2.15)
        if action in ("intro", "dialogue"):
            nod = 0.36 * pulse(t, 0.26, 0.72, 0.8, 1.25) + 0.3 * pulse(
                t,
                self.duration * 0.52,
                self.duration * 0.61,
                self.duration * 0.65,
                self.duration * 0.76,
            )
            tilt = (0.22 if action == "intro" else 0.53) * pulse(
                t,
                self.duration * 0.22,
                self.duration * 0.36,
                self.duration * 0.56,
                self.duration * 0.74,
            )
        dx = self.points[:, 0] - center
        dy = y - (collar - 12)
        angle = tilt * 0.115
        d[:, 0] += (-dy * math.sin(angle) + dx * (math.cos(angle) - 1)) * headness
        d[:, 1] += (dx * math.sin(angle) + dy * (math.cos(angle) - 1)) * headness
        d[:, 0] -= tilt * 2 * upper * (1 - headness)
        r = np.clip(
            (y - (face[10, 1] - 10)) / (max(1, face[152, 1] - face[10, 1]) + 10), 0, 1
        )
        d[:, 1] += nod * (upper * 2 + headness * (3.5 + 2.7 * np.sin(r * np.pi)))
        d[self.tags == "fixed"] = self.points[self.tags == "fixed"]
        return d

    def draw(self, t):
        if self.gesture is not None:
            return self.gesture.draw(t, self)
        d = self.motion(t)
        aperture, roundness = self.mouth(t)
        blink = 0.0
        # Periodic close (fast) and release (slower), including the bow hold.
        for center in (
            [1.31, 3.93]
            if self.action == "idle"
            else [0.83, 3.11 + self.phase * 0.08, 6.43 + self.phase * 0.1, 9.25]
        ):
            blink = max(
                blink, pulse(t, center - 0.09, center, center + 0.022, center + 0.14)
            )
        base = self.expression.render(aperture, roundness, blink)
        keep = self.keep
        m = transform_map(self.points[keep], d[keep], self.tris)
        color = apply_map(base, m)
        alpha = apply_map(self.alpha, m)
        rgb = color * alpha[:, :, None]
        out = np.clip(rgb + self.background * (1 - alpha[:, :, None]), 0, 255).astype(
            np.uint8
        )
        # Both plantar contacts and their shadows are fixed camera-space pixels.
        knee_y = np.max(self.base["joints"][[25, 26], 1])
        ankle_y = np.mean(self.base["joints"][[27, 28], 1])
        floor = np.clip((self.yrow - knee_y - 18) / (ankle_y - knee_y - 35), 0, 1)
        floor = floor * floor * (3 - 2 * floor)
        return np.rint(
            out * (1 - floor[:, :, None]) + self.base["image"] * floor[:, :, None]
        ).astype(np.uint8)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", required=True, type=Path)
    parser.add_argument("--study", required=True, type=Path)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("actor", choices=ACTORS)
    parser.add_argument("actions", nargs="+")
    args = parser.parse_args()
    actor = args.actor
    for action in args.actions:
        take = Take(actor, action, args.work, args.study, args.repo)
        dest = args.work / "keys" / actor / action
        dest.mkdir(parents=True, exist_ok=True)
        final = int(math.ceil((take.duration * 30 - 1) / 2)) * 2
        frames = range(0, final + 1, 2)
        # Each directory holds one generated take. A shorter recording can
        # replace an older one without leaving numbered tail frames for RIFE.
        (dest / "times.json").unlink(missing_ok=True)
        for old in dest.glob("*.png"):
            if old.stem.isdecimal() and int(old.stem) not in frames:
                old.unlink()
        for frame in frames:
            img = take.draw(min(take.duration, frame / 30))
            path = dest / f"{frame:04d}.png"
            if not cv2.imwrite(str(path), img, [cv2.IMWRITE_PNG_COMPRESSION, 1]):
                raise OSError(path)
        pack = args.repo / "apps/web/src/cast-video" / actor
        pack.mkdir(exist_ok=True, parents=True)
        cv2.imwrite(
            str(pack / "poster.webp"),
            take.base["image"],
            [cv2.IMWRITE_WEBP_QUALITY, 94],
        )
        with tempfile.NamedTemporaryFile(
            mode="w", dir=dest, suffix=".json.tmp", delete=False
        ) as marker:
            marker.write(
                json.dumps(
                    {
                        "fps": 30,
                        "frames": list(frames),
                        "seconds": [round(x / 30, 6) for x in frames],
                        "duration": take.duration,
                        "actor": actor,
                        "action": action,
                        "audio": str(take.audio.relative_to(args.repo))
                        if take.audio
                        else None,
                        "audio_sha256": hashlib.sha256(
                            take.audio.read_bytes()
                        ).hexdigest()
                        if take.audio
                        else None,
                    },
                    indent=2,
                )
                + "\n"
            )
        os.replace(marker.name, dest / "times.json")
        print(
            f"{actor} {action}: {len(frames)} 15Hz anatomical guides for {final + 1} frames, {take.duration:.2f}s",
            flush=True,
        )


if __name__ == "__main__":
    main()
