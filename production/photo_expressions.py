"""Register each character's own photographed lips and eyelids to a still-body take."""

import json
from pathlib import Path

import cv2
import numpy as np


class Plate:
    def __init__(self, body, target_face, donor, donor_face, ends, anchor, radii, down):
        a, b = ends
        self.center = target_face[anchor].astype(float)
        self.base_vec = target_face[b] - target_face[a]
        self.width = np.linalg.norm(self.base_vec)
        self.vector = donor_face[b] - donor_face[a]
        self.source_origin = donor_face[anchor]
        self.image = donor
        self.body = body
        self.radii = np.asarray(radii) * self.width
        self.down = down * self.width
        margin = int(np.ceil(self.width * 1.07)) + 2
        x, y = self.center.astype(int)
        self.box = (
            max(0, x - margin),
            max(0, y - margin),
            min(body.shape[1], x + margin + 1),
            min(body.shape[0], y + margin + 1),
        )

    def register(self, width_scale, height_scale, strength):
        x, y, x2, y2 = self.box
        base = self.body[y:y2, x:x2].astype(np.float32)

        def basis(vec):
            unit = vec / np.linalg.norm(vec)
            return np.array([[unit[0], -unit[1]], [unit[1], unit[0]]])

        rotation = basis(self.base_vec)
        axes = rotation @ np.diag([width_scale, height_scale]) @ basis(self.vector).T
        transform = axes * (self.width / np.linalg.norm(self.vector))
        offset = self.center - transform @ self.source_origin - [x, y]
        donor = cv2.warpAffine(
            self.image,
            np.column_stack([transform, offset]),
            (x2 - x, y2 - y),
            flags=cv2.INTER_LINEAR,
        ).astype(np.float32)
        yy, xx = np.mgrid[y:y2, x:x2]
        dx, dy = (
            np.stack([xx - self.center[0], yy - self.center[1]], axis=-1) @ rotation
        ).transpose(2, 0, 1)
        r = np.hypot(dx / self.radii[0], (dy - self.down) / self.radii[1])
        # Match the colour of the surrounding unexpressive skin, excluding the feature.
        ring = (r > 0.94) & (r < 1.12)
        if ring.any():
            donor += np.clip(np.median(base[ring] - donor[ring], axis=0), -58, 58)
        feather = np.clip((1.0 - r) / 0.27, 0, 1)
        alpha = (feather * feather * (3 - 2 * feather) * strength)[..., None]
        return np.clip(np.rint(base * (1 - alpha) + donor * alpha), 0, 255).astype(np.uint8)


class ExpressionRig:
    def __init__(self, study, actor, reg_image, reg_face):
        self.image = reg_image
        self.lips = None
        self.eyes = []
        self.lids = []
        self.irises = []
        self.smile = None
        self.cache = {}
        if len(reg_face) < 468:
            return
        data = Path(study) / ("data" if actor == "isol" else f"people/{actor}/data")
        landmarks = json.loads((data / "landmarks.json").read_text())
        if len(reg_face) >= 478:
            for start in (468, 473):
                iris = reg_face[start : start + 5]
                center = iris[0]
                radius = max(0.8, np.median(np.linalg.norm(iris[1:] - center, axis=1)))
                self.irises.append((center, radius))
        if actor in ("hana", "seorin") and (data / "smile.png").is_file() and "smile" in landmarks:
            donor = cv2.imread(str(data / "smile.png"))
            pts = np.asarray(landmarks["smile"], np.float32)[:, :2] * [
                donor.shape[1],
                donor.shape[0],
            ]
            self.smile = Plate(reg_image, reg_face, donor, pts, (61, 291), 0, (0.88, 0.60), 0.19)
        for name in ("mouth", "blink"):
            donor = cv2.imread(str(data / f"{name}.png"))
            points = np.array(landmarks[name], dtype=np.float32)[:, :2] * [
                donor.shape[1],
                donor.shape[0],
            ]
            if name == "mouth":
                self.lips = Plate(
                    reg_image, reg_face, donor, points, (61, 291), 0, (0.8, 0.58), 0.23
                )
            else:
                for left, right, upper, lower in [(33, 133, 159, 145), (362, 263, 386, 374)]:
                    # Anchor the centre between the canthi. The eyelid itself moves.
                    dst = np.vstack([reg_face, (reg_face[left] + reg_face[right]) * 0.5])
                    src = np.vstack([points, (points[left] + points[right]) * 0.5])
                    self.eyes.append(
                        Plate(
                            reg_image,
                            dst,
                            donor,
                            src,
                            (left, right),
                            -1,
                            (0.72, 0.39),
                            0,
                        )
                    )

                    # Both corners stay attached; the upper lid covers the iris.
                    # Keep the crease at the moving leading edge of the lid.
                    eye = self.eyes[-1]
                    x, y, x2, y2 = eye.box
                    yy, xx = np.mgrid[y:y2, x:x2].astype(np.float32)
                    cx = (reg_face[left, 0] + reg_face[right, 0]) * 0.5
                    halfwidth = max(1.0, abs(reg_face[right, 0] - reg_face[left, 0]) * 0.5)
                    unit = np.clip((xx - cx) / halfwidth, -1.0, 1.0)
                    aperture = np.sqrt(1.0 - unit * unit)
                    slope = (reg_face[right, 1] - reg_face[left, 1]) / (
                        reg_face[right, 0] - reg_face[left, 0] or 1
                    )
                    mid = (reg_face[left, 1] + reg_face[right, 1]) * 0.5
                    top = mid + slope * (xx - cx) + (reg_face[upper, 1] - mid) * aperture
                    travel = max(0.8, reg_face[lower, 1] - reg_face[upper, 1]) * aperture
                    self.lids.append((xx - x, yy - y, top - y, travel))

    def mouth_patch(self, aperture, roundness):
        # Evaluate lips at the continuous audio aperture. Snapping to a finite
        # mouth atlas causes the lips to pop on alternate high-rate frames.
        return self.lips.register(
            1.02 - 0.19 * roundness, 0.46 + 0.54 * aperture, min(1.0, aperture * 2.2)
        )

    def render(self, aperture, roundness, blink, gaze_x=0.0, gaze_y=0.0, smile=0.0):
        result = self.image.copy()
        if self.lips is None:
            return result
        if aperture > 0.001:
            x, y, x2, y2 = self.lips.box
            result[y:y2, x:x2] = self.mouth_patch(aperture, roundness)
        if self.smile is not None and smile > 0.01:
            x, y, x2, y2 = self.smile.box
            if "warm" not in self.cache:
                self.cache["warm"] = self.smile.register(1.04, 0.82, 1.0)
            roi = result[y:y2, x:x2]
            base = self.image[y:y2, x:x2]
            delta = self.cache["warm"].astype(np.float32) - base
            roi[:] = np.clip(np.rint(roi + smile * delta), 0, 255).astype(np.uint8)
        if abs(gaze_x) + abs(gaze_y) > 0.01 and blink < 0.8:
            for center, radius in self.irises:
                x, y = center
                extent = int(np.ceil(radius * 2.3))
                x0 = int(x) - extent
                y0 = int(y) - extent
                ww = extent * 2 + 1
                yy, xx = np.mgrid[y0 : y0 + ww, x0 : x0 + ww].astype(np.float32)
                phase = np.clip(
                    (1.65 - np.hypot((xx - x) / radius, (yy - y) / radius)) / 0.60, 0, 1
                )
                ux = xx - (gaze_x * radius * 0.56) * phase * (1 - blink)
                uy = yy - (gaze_y * radius * 0.32) * phase * (1 - blink)
                result[y0 : y0 + ww, x0 : x0 + ww] = cv2.remap(self.image, ux, uy, cv2.INTER_LINEAR)
        if blink > 0.01:
            for i, eye in enumerate(self.eyes):
                x, y, x2, y2 = eye.box
                key = ("eye", i)
                if key not in self.cache:
                    self.cache[key] = eye.register(1.0, 1.0, 1.0)
                xx, yy, top, travel = self.lids[i]
                closed = self.cache[key]
                # The closed exposure supplies the occluding lid, with the
                # photographed lash line riding the leading edge. The visible
                # iris below that edge stays sharp instead of dissolving away.
                lid = cv2.remap(
                    closed,
                    xx,
                    yy + (1.0 - blink) * travel,
                    cv2.INTER_LINEAR,
                    borderMode=cv2.BORDER_REPLICATE,
                )
                edge = top + blink * travel
                coverage = np.clip(edge - yy + 0.65, 0, 1) * np.clip(blink * 5.0, 0, 1)
                # Localize the replacement to the eye so surrounding skin and
                # an adjacent overlapping patch hold their original position.
                radius = np.hypot(
                    (xx - (eye.center[0] - x)) / eye.radii[0],
                    (yy - (eye.center[1] - y)) / eye.radii[1],
                )
                feather = np.clip((1.0 - radius) / 0.27, 0, 1)
                mix = (coverage * feather)[..., None]
                roi = result[y:y2, x:x2]
                roi[:] = np.rint(roi * (1 - mix) + lid * mix).astype(np.uint8)
        return result
