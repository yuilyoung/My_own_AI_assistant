"""Time the photographic movement, gaze and Korean syllables on the same clock."""

import hashlib
import json
import math

import cv2
import numpy as np
from author import W, H, pulse
from photo_expressions import ExpressionRig


def face_track(images, parent, cache):
    digest = hashlib.sha256()
    for image in images:
        digest.update(image.tobytes())
    fingerprint = digest.hexdigest()
    if cache.is_file():
        with np.load(cache, allow_pickle=False) as stored:
            if (
                "source_sha256" in stored
                and stored["source_sha256"].item() == fingerprint
            ):
                return stored["coords"]
    import mediapipe as mp

    points = []
    with mp.solutions.face_mesh.FaceMesh(
        static_image_mode=True, refine_landmarks=True, min_detection_confidence=0.25
    ) as mesh:
        for im in images:
            # The entire head stays inside this upper-body crop on the fixed stage.
            rgb = cv2.cvtColor(im[:290, 68:344], cv2.COLOR_BGR2RGB)
            result = mesh.process(cv2.resize(rgb, (390, 410)))
            if result.multi_face_landmarks:
                pts = np.array(
                    [
                        [68 + p.x * 276, p.y * 290]
                        for p in result.multi_face_landmarks[0].landmark
                    ],
                    np.float32,
                )
            else:
                pts = np.full((478, 2), np.nan, np.float32)
            points.append(pts)
    points = np.array(points)
    np.savez_compressed(cache, coords=points, source_sha256=fingerprint)
    return points


class Gesture:
    def __init__(self, work, study, actor, action):
        self.action = action
        parent = (
            work
            / "registered-poses"
            / actor
            / ("bow" if action == "greeting" else action)
        )
        source = json.loads((parent / "source.json").read_text())
        self.count = source.get("subdivisions", 16)
        self.images = [
            cv2.imread(str(parent / f"{k:02d}.png")) for k in range(self.count + 1)
        ]
        if any(p is None for p in self.images):
            raise ValueError(f"Missing gesture plate in {parent}")
        self.track = face_track(self.images, parent, parent / "faces.npz")
        self.study = study
        self.actor = actor
        self.expr = {}
        self.yy, self.xx = np.mgrid[:H, :W].astype(np.float32)
        self.grid = np.stack([self.xx, self.yy], axis=-1)
        self.optical = []
        # Short-distance displacement between consecutively inferred photos. This
        # sub-frame resampling permits independent gaze/shoulder/hip phase curves.
        solver = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
        grays = [cv2.cvtColor(im, cv2.COLOR_BGR2GRAY) for im in self.images]
        for left, right in zip(grays, grays[1:]):
            self.optical.append(
                (solver.calc(left, right, None), solver.calc(right, left, None))
            )

    def layer(self, index, aperture, roundness, blink):
        if not np.isfinite(self.track[index]).all():
            return self.images[index]
        if index not in self.expr:
            self.expr[index] = ExpressionRig(
                self.study, self.actor, self.images[index], self.track[index]
            )
        return self.expr[index].render(aperture, roundness, blink)

    def sample(self, phase, aperture, roundness, blink):
        i = np.minimum(np.floor(phase).astype("int32"), self.count - 1)
        out = np.empty((H, W, 3), np.uint8)
        selected = np.unique(i)
        imgs = {}
        for k in selected:
            rows = np.flatnonzero(i == k)
            y0, y1 = rows[0], rows[-1] + 1
            z = (phase[y0:y1] - k).astype("float32")[:, None, None]
            grid = self.grid[y0:y1]
            fwd, bwd = self.optical[k]
            for pos in [k, k + 1]:
                if pos not in imgs:
                    imgs[pos] = self.layer(pos, aperture, roundness, blink)
            left = cv2.remap(
                imgs[k],
                grid - fwd[y0:y1] * z,
                None,
                cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_REPLICATE,
            )
            right = cv2.remap(
                imgs[k + 1],
                grid - bwd[y0:y1] * (1 - z),
                None,
                cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_REPLICATE,
            )
            # Already co-registered through real optical flow before temporal mixing.
            mix = np.clip(np.rint(left * (1 - z) + right * z), 0, 255).astype("uint8")
            out[rows] = mix[rows - y0]
        return out

    def draw(self, t, take):
        blink = max(
            pulse(t, c - 0.09, c, c + 0.018, c + 0.14)
            for c in (0.92, 3.3 + take.phase * 0.07, 6.25 + take.phase * 0.1, 9.25)
        )
        aperture, roundness = take.mouth(t)
        rows = np.arange(H)
        if self.action in ("greeting", "bow"):
            # Head leads the hip hinge on descent. The torso starts the return;
            # the downward gaze settles last. Change phase smoothly over the trunk.
            head = pulse(t, 0.1, 0.99, 1.2, 2.22)
            body = pulse(t, 0.15, 1.04, 1.17, 2.16)
            upper = np.clip((260 - rows) / 105, 0, 1)
            upper = upper * upper * (3 - 2 * upper)
            phase = body + (head - body) * upper
        else:
            body = pulse(t, 0.17, 0.93, 1.66, 2.57)
            gaze = pulse(t, 0.09, 0.78, 1.65, 2.5)
            phase = np.full(H, body)
        film = self.sample(
            np.clip(phase * self.count, 0, self.count), aperture, roundness, blink
        )
        if self.action == "point" and abs(gaze - body) > 0.001:
            # Only the face turns toward the target early. The moving hand can
            # reach eye level and must follow a single forearm phase end to end.
            head = self.sample(
                np.full(H, gaze * self.count), aperture, roundness, blink
            )
            f = take.base["face"]
            center = (f[10] + f[152]) / 2
            width = np.linalg.norm(f[234] - f[454])
            height = np.linalg.norm(f[10] - f[152])
            radius = np.hypot(
                (self.xx - center[0]) / (width * 0.8),
                (self.yy - center[1]) / (height * 0.9),
            )
            mix = np.clip((1.1 - radius) / 0.28, 0, 1)[:, :, None]
            film = np.rint(film * (1 - mix) + head * mix).astype(np.uint8)
        # Quiet weight shift and breathing stay above planted knees. All contact
        # pixels, including the floor shadows, come from the neutral photographic plate.
        j = take.base["joints"]
        shoulder = j[[11, 12]].mean(0)
        knee = j[[25, 26], 1].mean()
        ankle = j[[27, 28], 1].mean()
        upper = np.clip((knee - self.yy) / (knee - shoulder[1]), 0, 1)
        env = pulse(t, 0, 0.33, max(0.4, take.duration - 0.44), take.duration)
        breath = (math.sin(1.24 * t + take.phase) - math.sin(take.phase)) * env
        dx = upper * breath * 1.35
        dy = -upper * breath * 1.5
        # Wrist rotation about the actual raised forearm. The radius is restricted
        # to the hand/forearm on the gesture side so the temples stay on their marks.
        if self.action == "wave" and 0.85 < t < 1.95:
            # The primary arm author may supply camera-space wrist coordinates.
            src = take.other["joints"]
            wrist = src[16]
            elbow = src[14]
            a = (
                math.sin((t - 0.85) * math.pi * 3.7)
                * pulse(t, 0.85, 1.02, 1.73, 1.95)
                * 0.105
            )
            radius = np.hypot((self.xx - wrist[0]) / 39, (self.yy - wrist[1]) / 63)
            weight = np.clip(1.4 - radius, 0, 1)
            dx -= a * (self.yy - elbow[1]) * weight
            dy += a * (self.xx - elbow[0]) * weight
        film = cv2.remap(
            film,
            np.stack([self.xx - dx, self.yy - dy], axis=-1),
            None,
            cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_REPLICATE,
        )
        anchor = np.clip((self.yy - (ankle - 65)) / 36, 0, 1)[:, :, None]
        return np.rint(film * (1 - anchor) + take.base["image"] * anchor).astype(
            "uint8"
        )
