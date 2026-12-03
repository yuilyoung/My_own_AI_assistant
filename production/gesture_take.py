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
        self.arm_anchors = None
        if action == "wave" and len(source["photographs"]) == 5:
            from arm_guides import aligned_frame, read_arm_plate
            from author import read_plate

            reg = work / "registration" / actor
            neutral = read_plate(reg, "body-front")
            self.arm_anchors = [
                aligned_frame(
                    neutral, read_arm_plate(reg, name, action), name == "body-front"
                ).joints
                for name in source["photographs"]
            ]
        if self.arm_anchors is not None and actor == "hana":
            from arm_guides import interpolate_bones

            self.arc_phase = np.linspace(0, self.count, 129)
            curve = []
            for position in self.arc_phase:
                index = min(int(position // 4), 3)
                joints = interpolate_bones(
                    self.arm_anchors[index],
                    self.arm_anchors[index + 1],
                    position / 4 - index,
                )
                curve.append(joints[2:])
            length = np.linalg.norm(np.diff(curve, axis=0), axis=2).mean(axis=1)
            self.arc_distance = np.r_[0, np.cumsum(length)]
            self.arc_distance /= self.arc_distance[-1]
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

    def sample_fast_wrist(self, progress, aperture, roundness, blink):
        from arm_guides import interpolate_bones, matrix

        def joints(position):
            section = min(int(position // 4), 3)
            return interpolate_bones(
                self.arm_anchors[section],
                self.arm_anchors[section + 1],
                (position - 4 * section) / 4,
            )

        index = int(np.clip(np.rint(progress), 0, self.count))
        image = self.layer(index, aperture, roundness, blink)
        previous = joints(index)
        target = joints(progress)
        # During the fast half-turn a dense two-image blend can draw both palms.
        # Sample one registered exposure, moving its intact forearm and fingers
        # through the remaining fractional turn. RIFE fills the next 30Hz frame.
        wrist = target[2]
        tip = target[3]
        elbow = target[1]

        def near_segment(a, b, radius):
            segment = b - a
            delta = self.grid - a
            projection = np.clip(
                (delta @ segment) / max(1, np.dot(segment, segment)), 0, 1
            )
            distance = np.linalg.norm(delta - projection[:, :, None] * segment, axis=2)
            u = np.clip((radius + 18 - distance) / 18, 0, 1)
            return u * u * (3 - 2 * u)

        fore = near_segment(elbow, wrist, 18)
        hand = near_segment(wrist, tip, 25)
        fmat = matrix(target[1], target[2], previous[1], previous[2])
        hmat = matrix(target[2], target[3], previous[2], previous[3])
        fgrid = self.grid @ fmat[:, :2].T + fmat[:, 2]
        hgrid = self.grid @ hmat[:, :2].T + hmat[:, 2]
        # At their shared wrist both transforms reach the same measured cuff.
        coords = (
            self.grid
            + (fgrid - self.grid) * (fore * (1 - hand))[:, :, None]
            + (hgrid - self.grid) * hand[:, :, None]
        )
        return cv2.remap(
            image,
            coords.astype("float32"),
            None,
            cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_REPLICATE,
        )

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
            if self.arm_anchors is not None and self.actor == "hana":
                # Her third photographic interval contains nearly half the wrist path.
                # Allocate time by hand travel distance, including gentle acceleration
                # and deceleration, to bound displacement between RIFE inputs.
                def travel(value):
                    v = float(np.clip(value, 0, 1))
                    a = 0.16
                    if v < a:
                        return v * v / (2 * a * (1 - a))
                    if v > 1 - a:
                        return 1 - (1 - v) ** 2 / (2 * a * (1 - a))
                    return (v - a / 2) / (1 - a)

                distance = travel((t - 0.09) / 1.22) * (1 - travel((t - 1.90) / 1.22))
                body = (
                    float(np.interp(distance, self.arc_distance, self.arc_phase))
                    / self.count
                )
            phase = np.full(H, body)
        if self.arm_anchors is not None:
            film = self.sample_fast_wrist(
                float(body * self.count), aperture, roundness, blink
            )
        else:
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
