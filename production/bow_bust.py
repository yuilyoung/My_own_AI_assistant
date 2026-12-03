"""Reproject the photographed head, collar, hair and chest as a continuous surface."""

from pathlib import Path

import cv2
import numpy as np
from native_rig import H, W, ease
from scipy.spatial import Delaunay


def landmarks(data, head):
    """Fiducials on one intact exposure, including the outline around both shoulders."""
    head["face"][:468]
    alpha = data["alpha"].astype(np.float32) / 255
    pose = data["joints"]
    shoulder = pose[[11, 12]].mean(axis=0)
    hip = pose[[23, 24]].mean(axis=0)
    top = head["top"]
    ear = head["ear"]
    span = np.linalg.norm(pose[11] - pose[12])
    lower = shoulder[1] + (hip[1] - shoulder[1]) * 0.91
    pts = []
    head_weights = []
    native_weights = []

    def add(x, y, head_weight, fit_lower):
        pts.append([x, y])
        head_weights.append(head_weight)
        native_weights.append(fit_lower)

    # The hair and blouse overlap in the same exposure. There is no independent
    # silhouette cut under a chin, behind an ear, or along the front of a collar.
    for section, levels in enumerate(
        (
            (0, 0.025, 0.065, 0.12, 0.2, 0.31, 0.43, 0.54, 0.65, 0.77, 0.88, 1.0),
            (0.08, 0.17, 0.29, 0.43, 0.57, 0.71, 0.85, 1.0),
        )
    ):
        for u in levels:
            y = (
                top + (shoulder[1] - top) * u
                if section == 0
                else shoulder[1] + (lower - shoulder[1]) * u
            )
            scan = int(np.clip(round(y), 0, H - 1))
            xs = np.flatnonzero(alpha[scan] > 0.4)
            if len(xs) < 2:
                xs = [ear[0] - 2, ear[0] + 2]
            lo, hi = xs[0] - 4.0, xs[-1] + 4.0
            weight = float(1 - ease((u - 0.38) / 0.53)) if section == 0 else 0.0
            lower_weight = 0.0 if section == 0 else float(ease((u - 0.42) / 0.50))
            for u_x in (0.0, 1.0) if section == 0 else (0.0, 0.13, 0.30, 0.50, 0.70, 0.87, 1.0):
                add(lo + (hi - lo) * u_x, y, weight, lower_weight)
    # Include a narrow exterior band of real studio pixels; this prevents a
    # sampled edge against grey from ever reading an unrelated patch of skin.
    for u in (0.0, 0.5, 1.0):
        add(ear[0] + (u - 0.5) * span * 1.02, top - 11, 1.0, 0.0)
        add(shoulder[0] + (u - 0.5) * span * 2.3, lower + 16, 0.0, 1.0)
    return np.float32(pts), np.float32(head_weights), np.float32(native_weights)


def collar_fiducials(picture, head):
    """Follow the real skin-to-garment line, including its disappearance under a lowered jaw."""
    face = head["face"]
    jaw = face[152]
    span = head["span"]
    yc = cv2.cvtColor(picture, cv2.COLOR_BGR2YCrCb)
    cheek = face[50].round().astype(int)
    # Match the threshold to the actor. This separates a cream knit from skin,
    # which a fixed skin-colour classifier cannot reliably do.
    sample = yc[cheek[1] - 3 : cheek[1] + 4, cheek[0] - 3 : cheek[0] + 4]
    cr_ref, cb_ref = np.median(sample, axis=(0, 1))[1:]
    xs = np.array([-0.64, -0.44, -0.23, 0, 0.23, 0.44, 0.64]) * span + jaw[0]
    ys = []
    for unit, xf in zip(np.linspace(-1, 1, len(xs)), xs, strict=True):
        x = round(xf)
        start = round(jaw[1] - 2 - 4 * unit**2)
        colors = np.median(yc[start : start + 46, x - 1 : x + 2], axis=1)
        skin = (
            (colors[:, 0] > 64)
            & (colors[:, 1] >= np.clip(cr_ref - 3.0, 140.5, 143.0))
            & (colors[:, 2] < np.clip(cb_ref + 7.0, 122.0, 127.0))
        )
        rest = np.convolve((~skin).astype(np.int32), np.ones(4, np.int32), mode="valid")
        ends = np.flatnonzero(rest >= 3)
        cut = start + (int(ends[0]) if len(ends) else 35)
        ys.append(max(jaw[1] + 1.1 - 3 * unit**2, cut))
    ys = np.median(np.stack([np.r_[ys[0], ys[:-1]], ys, np.r_[ys[1:], ys[-1]]]), axis=0)
    return np.float32(
        [[x, y + off * span] for off in (0, 0.10, 0.26, 0.50) for x, y in zip(xs, ys, strict=True)]
    )


def aligned_transition(a, b, weight):
    first = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY)
    second = cv2.cvtColor(b, cv2.COLOR_BGR2GRAY)
    flow = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
    flow.setFinestScale(0)
    ab = flow.calc(first, second, None)
    ba = flow.calc(second, first, None)
    xx, yy = np.meshgrid(
        np.arange(a.shape[1], dtype=np.float32), np.arange(a.shape[0], dtype=np.float32)
    )

    def transport(picture, direction, scale):
        # Sampling backwards reads a single intact source location, so the
        # moving shoulder seam is never left behind in one static exposure.
        return cv2.remap(
            picture,
            xx + direction[:, :, 0] * scale,
            yy + direction[:, :, 1] * scale,
            cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_REPLICATE,
        ).astype(np.float32)

    before = transport(a, ba, weight)
    after = transport(b, ab, 1 - weight)
    # A narrow continuous visibility ramp avoids abrupt high-frequency swaps.
    # Well-registered pores and fabric texture can agree at the same pixel;
    # inconsistent edges form a local surface occlusion.
    low_a = cv2.GaussianBlur(before, (0, 0), 1.15)
    low_b = cv2.GaussianBlur(after, (0, 0), 1.15)
    detail_weight = float(ease((weight - 0.17) / 0.66))
    image = (
        (1 - weight) * low_a
        + weight * low_b
        + (1 - detail_weight) * (before - low_a)
        + detail_weight * (after - low_b)
    )
    return np.clip(image, 0, 255).astype(np.uint8)


class BowBust:
    def __init__(self, work, actor, rig, head):
        self.rig, self.head = rig, head
        self.plates = []
        for i, (name, h) in enumerate(head.items):
            with np.load(Path(work) / "registration" / actor / (name + ".npz")) as npz:
                data = dict(npz)
            extra, self.head_weights, self.native_weights = landmarks(data, h)
            self.plates.append(
                {
                    "head": h,
                    "data": data,
                    "extra": extra,
                    "shoulder": data["joints"][[11, 12]].mean(axis=0),
                    "width": np.linalg.norm(data["joints"][11] - data["joints"][12]),
                }
            )
        neutral = self.plates[0]
        # Contact under the jaw changes visibility quickly. Keep a narrow strip
        # of the photographed throat/collar locally undistorted instead of
        # stretching three pixels of a hidden ribbon across a newly open neck.
        for plate in self.plates:
            plate["throat"] = collar_fiducials(plate["data"]["image"], plate["head"])
        self.expr = head.expressions
        self.geom = rig.geometry(neutral["extra"])
        self.shoulder_geom = rig.geometry(rig.pose[[11, 12]])
        self.lower_y = rig.should2[1] + (rig.hip2[1] - rig.should2[1]) * 0.80
        self.join_geom = rig.geometry(np.float32([[rig.should2[0], self.lower_y]]))
        self.source = [
            np.vstack([p["head"]["face"][:468], p["throat"], p["extra"]]).astype(np.float32)
            for p in self.plates
        ]
        # Remove coincident feature indices once: every exposure must then have
        # the same triangulation for the jaw, neckline and fabric between them.
        ref = self.source[0]
        valid = []
        for k, v in enumerate(ref):
            # The bowed chin enters the former chest projection. A torso control
            # in that occluded patch would pull an isolated thread of skin out
            # of the jaw. Let the connected jaw and throat define its surface.
            if k >= 468 + len(neutral["throat"]) and any(
                abs(src[k, 0] - plate["head"]["face"][152, 0]) < plate["head"]["span"] * 0.65
                and plate["head"]["face"][10, 1]
                < src[k, 1]
                < plate["head"]["face"][152, 1] + plate["head"]["span"] * 0.57
                for src, plate in zip(self.source, self.plates, strict=True)
            ):
                continue
            if not valid or np.min(np.linalg.norm(ref[valid] - v, axis=1)) > 1.1:
                valid.append(k)
        self.keep = np.array(valid)
        self.tri = [
            np.ascontiguousarray(Delaunay(source[self.keep]).simplices, np.int32)
            for source in self.source
        ]
        self.sentinel = -1e3
        self.rows = np.arange(H, dtype=np.float32)[:, None, None]

    def render(self, c, aperture, roundness, blink, body_image, xy):
        face, lo, hi, q = self.head.geometry(c)
        # The common target follows the rigid skull and animated shoulders.
        # Interpolation changes the visible torso surface as the upper back turns.
        sh = self.rig.pose_points(self.shoulder_geom, c)[0].mean(axis=0)
        ear = face[[234, 454]].mean(axis=0)
        eye_span = np.linalg.norm(face[33] - face[263])
        neutral = self.plates[0]
        native = self.rig.pose_points(self.geom, c)[0]

        def outline(index):
            p = self.plates[index]
            h = p["head"]
            hw = self.head_weights[:, None]
            nw = self.native_weights[:, None]
            head_scale = np.clip(eye_span / h["span"], 0.86, 1.20)
            torso_scale = np.clip(neutral["width"] / p["width"], 0.85, 1.18)
            head_pts = ear + (p["extra"] - h["ear"]) * head_scale
            torso_pts = sh + (p["extra"] - p["shoulder"]) * torso_scale
            return ((1 - hw) * torso_pts + hw * head_pts) * (1 - nw) + native * nw

        extra = outline(lo) * (1 - q) + outline(hi) * q

        def under_chin(index):
            p = self.plates[index]
            jaw = p["head"]["face"][152]
            return face[152] + (p["throat"] - jaw) * np.clip(
                eye_span / p["head"]["span"], 0.90, 1.1
            )

        throat = (1 - q) * under_chin(lo) + q * under_chin(hi)
        dest = np.vstack([face[:468], throat, extra])[self.keep]
        height = min(H, max(1, int(np.ceil(dest[:, 1].max())) + 3))

        def warp(index):
            p = self.plates[index]
            vertices = np.ascontiguousarray(
                np.column_stack(
                    (
                        dest,
                        np.ones(len(dest)),
                        self.source[index][self.keep],
                        np.ones(len(dest)),
                    )
                ),
                np.float32,
            )
            uv = np.full((height, W, 2), self.sentinel, np.float32)
            z = np.full((height, W), -1e20, np.float32)
            tri = self.tri[index]
            self.rig.mapper(
                W,
                height,
                vertices.ctypes.data,
                tri.ctypes.data,
                len(tri),
                z.ctypes.data,
                uv.ctypes.data,
            )
            # Preserve original contact between the jaw, collar and side hair;
            # the only alpha mask is the outside edge of the entire performer.
            tex = (
                p["data"]["image"]
                if p["head"].get("occluded")
                else self.expr[index].render(
                    aperture,
                    roundness,
                    blink,
                    c["gaze_x"],
                    c["gaze_y"],
                    c.get("smile", 0.0),
                )
            )
            picture = cv2.remap(tex, uv, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
            alpha = p["data"]["alpha"].astype(np.float32) / 255
            al = cv2.remap(alpha, uv, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)[
                :, :, None
            ]
            return picture.astype(np.float32), al

        def exposure(index):
            material, alpha = warp(index)
            _, labels, stats, _ = cv2.connectedComponentsWithStats(
                (alpha[:, :, 0] > 0.40).astype(np.uint8)
            )
            if len(stats) > 1:
                main = (labels == 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])).astype(np.uint8)
                alpha *= cv2.dilate(main, np.ones((3, 3), np.uint8))[:, :, None]
            return np.clip(material * alpha + self.rig.bg[:height] * (1 - alpha), 0, 255).astype(
                np.uint8
            )

        if q < 0.002:
            image = exposure(lo)
        elif q > 0.998:
            image = exposure(hi)
        else:
            # The views already share all anatomical landmarks. Transport the
            # remaining hair and fabric texture towards its position at this
            # shutter before resolving visibility between the two exposures.
            a = exposure(lo)
            b = exposure(hi)
            image = aligned_transition(a, b, q)
        join_y = self.rig.pose_points(self.join_geom, c)[0][0, 1]
        blend = 1 - ease((self.rows[:height] - join_y + 27) / 34)
        updated = body_image.copy()
        updated[:height] = np.clip(image * blend + updated[:height] * (1 - blend), 0, 255).astype(
            np.uint8
        )
        return updated
