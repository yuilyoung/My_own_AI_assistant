"""Render a full photographic arm on a fixed-length skeleton at each 30 Hz shutter.

The arm and hand use spatial opacity mattes. A frame never crossfades two
exposures or resamples a neighbouring video frame.
"""

import argparse
import hashlib
import json
import math
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np
from scipy.ndimage import distance_transform_edt
from scipy.spatial import Delaunay

cv2.setNumThreads(1)
W, H = 384, 640
YY, XX = np.mgrid[:H, :W].astype("float32")
GRID = np.stack([XX, YY], axis=-1)
ACTORS = ["hana", "isol", "seorin", "doyun", "jihu", "hyeonu"]
DEG = np.pi / 180


def unit(v):
    return np.asarray(v) / max(1e-7, np.linalg.norm(v))


def rot(a):
    return np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])


def angle(v):
    return math.atan2(v[1], v[0])


def wrap(a):
    return (a + np.pi) % (2 * np.pi) - np.pi


def ease(t):
    t = np.clip(t, 0, 1)
    return t * t * t * (10 + t * (-15 + 6 * t))


def phase(t, start, peak, hold, end):
    return float(ease((t - start) / (peak - start)) * (1 - ease((t - hold) / (end - hold))))


def read_npz(path):
    with np.load(path) as f:
        return {k: f[k] for k in f.files}


def direction(a):
    return np.array([math.cos(a), math.sin(a)])


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def blend(background, color, alpha):
    a = alpha[..., None]
    return np.uint8(np.clip(np.rint(color * a + background * (1 - a)), 0, 255))


def segment_distance(pts, a, b):
    v = b - a
    fraction = np.clip(((pts - a) @ v) / max(np.dot(v, v), 0.001), 0, 1)
    return np.linalg.norm(pts - (a + fraction[..., None] * v), axis=-1)


def placement(a, b, c, d):
    u = unit(b - a)
    v = unit(d - c)
    ap = np.column_stack([u, [-u[1], u[0]]])
    dp = np.column_stack([v, [-v[1], v[0]]])
    linear = dp @ np.diag([np.linalg.norm(d - c) / np.linalg.norm(b - a), 1]) @ ap.T
    return np.float32(np.column_stack([linear, c - linear @ a]))


def read_points(path):
    return np.float32(json.loads(path.read_text())["points"])


class Hand:
    def __init__(self, image, alpha, points):
        self.image = image
        self.alpha = alpha.astype("float32") / 255
        self.joints = points.astype("float64")
        ys, xs = np.where(alpha > 8)
        if not xs.size:
            raise ValueError("empty hand matte")
        x0, x1 = max(0, int(xs.min()) - 4), min(W - 1, int(xs.max()) + 5)
        y0, y1 = max(0, int(ys.min()) - 4), min(H - 1, int(ys.max()) + 5)
        gx, gy = np.meshgrid(np.arange(x0, x1 + 5, 5.0), np.arange(y0, y1 + 5, 5.0))
        contours, _ = cv2.findContours(
            np.uint8(alpha > 75), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )
        border = np.concatenate(
            [cv2.approxPolyDP(c, 0.8, True).reshape(-1, 2) for c in contours if len(c) > 2]
        )
        self.verts = np.unique(
            np.round(
                np.vstack([np.column_stack([gx.ravel(), gy.ravel()]), border, points]),
                2,
            ),
            axis=0,
        )
        self.tris = Delaunay(self.verts).simplices
        self.bones = []
        for start in (1, 5, 9, 13, 17):
            self.bones.extend(
                [
                    (0, start),
                    (start, start + 1),
                    (start + 1, start + 2),
                    (start + 2, start + 3),
                ]
            )
        ds = np.column_stack(
            [segment_distance(self.verts, points[a], points[b]) for a, b in self.bones]
        )
        values = np.exp(-(ds**2 - (ds.min(1) ** 2)[:, None]) / (2 * 2.25**2))
        self.weights = values / values.sum(axis=1)[:, None]
        self.src_axis = angle(points[9] - points[0])
        # Extrapolate *photographed skin* into UV coordinates temporarily hidden
        # by a folded finger; a missing UV sample may never mean transparent skin.
        r, g, b = (image[:, :, c].astype(float) for c in (2, 1, 0))
        skin = (r > g + 3) & (r > b + 6)
        inside = cv2.erode(np.uint8((self.alpha > 0.80) & skin), np.ones((3, 3), "uint8")).astype(
            bool
        )
        rows, cols = distance_transform_edt(~inside, return_distances=False, return_indices=True)
        self.opaque_texture = image[rows, cols]
        self.diffuse = cv2.GaussianBlur(self.opaque_texture, (7, 7), 1.45)

    def retarget(self, joints):
        # Skin a single photographic hand. Each vertex is repositioned by its
        # local bones; texture is read once at every visible output pixel.
        dest = np.zeros_like(self.verts)
        for n, (a, b) in enumerate(self.bones):
            mat = placement(self.joints[a], self.joints[b], joints[a], joints[b])
            transformed = self.verts @ mat[:, :2].T + mat[:, 2]
            dest += self.weights[:, n, None] * transformed
        return dest

    def sample(self, dest, joints, box):
        lo, hi = box
        gx, gy = np.meshgrid(np.arange(lo[0], hi[0]), np.arange(lo[1], hi[1]))
        grid = np.dstack([gx, gy]).astype("float32")
        # Select real source UVs on the same phalanx to cover previously occluded
        # skin. This is also well-defined at the wrist underneath the shirt cuff.
        coords = np.empty_like(grid)
        nearest = np.full(grid.shape[:2], np.inf)
        radiance = np.zeros_like(grid, shape=(*grid.shape[:2], 3))
        total = np.zeros(grid.shape[:2], "float32")
        for a, b in self.bones:
            distance = segment_distance(grid, joints[a], joints[b])
            use = distance < nearest
            nearest[use] = distance[use]
            uv = placement(joints[a], joints[b], self.joints[a], self.joints[b])
            coords[use] = grid[use] @ uv[:, :2].T + uv[:, 2]
            softness = np.exp(-np.minimum(distance**2, 640) / 24).astype("float32")
            layer = cv2.remap(
                self.diffuse,
                np.float32(grid @ uv[:, :2].T + uv[:, 2]),
                None,
                cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_REPLICATE,
            )
            radiance += softness[..., None] * layer
            total += softness
        direct = np.full_like(grid, -100)
        for ti in self.tris:
            tri = np.float32(dest[ti])
            minp = np.maximum(np.floor(tri.min(0) - 1).astype(int), lo)
            maxp = np.minimum(np.ceil(tri.max(0) + 2).astype(int), hi)
            if (maxp <= minp).any():
                continue
            mat = cv2.getAffineTransform(tri, np.float32(self.verts[ti]))
            mask = np.zeros((maxp[1] - minp[1], maxp[0] - minp[0]), np.uint8)
            cv2.fillConvexPoly(mask, np.int32(np.rint((tri - minp) * 16)), 1, shift=4)
            area = np.s_[minp[1] - lo[1] : maxp[1] - lo[1], minp[0] - lo[0] : maxp[0] - lo[0]]
            keep = mask.astype(bool)
            direct[area][keep] = grid[area][keep] @ mat[:, :2].T + mat[:, 2]
        alpha = cv2.remap(self.alpha, direct, None, cv2.INTER_LINEAR)
        use = alpha > 0.68
        coords[use] = direct[use]
        sharp = cv2.remap(
            self.opaque_texture,
            coords,
            None,
            cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_REPLICATE,
        )
        # A whole-body matte underestimates fingertips. For directly observed
        # UVs retain the original photograph's nails, highlights and creases.
        recorded = cv2.remap(self.image, direct, None, cv2.INTER_LINEAR)
        sharp[use] = recorded[use]
        diffuse = np.uint8(np.clip(radiance / np.maximum(total[..., None], 1e-12), 0, 255))
        return sharp, alpha, diffuse


def distance_field(matte):
    binary = np.uint8(matte > 0.45)
    return cv2.distanceTransform(binary, cv2.DIST_L2, 5) - cv2.distanceTransform(
        1 - binary, cv2.DIST_L2, 5
    )


def hand_surface(joints, elbow, radius, grid):
    # Continuous tapered phalanges and a shared metacarpal surface. Contour
    # coverage is computed at the shutter time, independent of source UV seams.
    wrist = joints[0]
    palm_axis = unit(joints[9] - wrist)
    fore_axis = unit(wrist - elbow)
    normal = np.array([-fore_axis[1], fore_axis[0]])
    palm_normal = np.array([-palm_axis[1], palm_axis[0]])
    wrist_width = radius * 2.40

    def polygon(pts):
        pts = cv2.convexHull(np.float32(pts - grid[0, 0]))
        mask = np.zeros(grid.shape[:2], np.uint8)
        cv2.fillConvexPoly(mask, np.int32(np.rint(pts * 16)), 1, shift=4)
        return distance_field(mask)

    # The wrist continues proximally under the cuff, including when the palm
    # flexes and the visible cuff points a different direction to the fingers.
    bridge = polygon(
        np.array(
            [
                wrist - fore_axis * 17 + normal * wrist_width * 1.19,
                wrist - fore_axis * 17 - normal * wrist_width * 1.19,
                wrist - normal * wrist_width,
                wrist + normal * wrist_width,
                wrist + palm_axis * 7 + palm_normal * wrist_width,
                wrist + palm_axis * 16 - palm_normal * wrist_width * 1.07,
                wrist + palm_axis * 16 + palm_normal * wrist_width * 1.07,
            ]
        )
    )
    palm = polygon(
        np.vstack(
            [
                wrist + palm_normal * wrist_width,
                wrist - palm_normal * wrist_width,
                joints[[1, 2, 5, 9, 13, 17]],
                wrist + palm_axis * 3.5,
            ]
        )
    )
    for digit, start in enumerate((1, 5, 9, 13, 17)):
        width = radius * [1.04, 1.02, 1.05, 0.93, 0.80][digit]
        for n in range(3):
            a, b = joints[start + n : start + n + 2]
            v = b - a
            progress = np.clip(((grid - a) @ v) / max(v @ v, 0.001), 0, 1)
            d = np.linalg.norm(grid - (a + progress[..., None] * v), axis=-1)
            thickness = width * (1 - 0.105 * (n + progress))
            palm = np.maximum(palm, thickness - d)
    return palm, bridge


class Take:
    def __init__(self, root, actor, gesture):
        self.root = root
        self.actor = actor
        self.gesture = gesture
        self.order = ACTORS.index(actor)
        reg = root / "registration" / actor
        src = root / "arm-sources" / actor
        self.base = read_npz(reg / "body-front.npz")
        self.target = read_npz(reg / (gesture + ".npz"))
        self.image = self.base["image"]
        self.background = self.base["background"]
        self.joints = self.base["joints"]
        self.neutral_hand = read_points(src / "body-front-hand.json")
        self.target_hand = read_points(src / (gesture + "-hand.json"))
        self.s, self.e, self.w = self.joints[[12, 14, 16]].astype(float)
        self.w = self.neutral_hand[0].astype(float)
        self.span = np.linalg.norm(self.joints[11] - self.s)
        self.upper = np.linalg.norm(self.e - self.s)
        self.fore = np.linalg.norm(self.w - self.e)
        self.upper_angle = angle(self.e - self.s)
        self.fore_angle = angle(self.w - self.e)
        self.rest_hand_angle = angle(self.neutral_hand[9] - self.neutral_hand[0])
        self.hand = Hand(
            self.target["original"],
            cv2.imread(str(src / (gesture + "-hand-matte.png")), 0),
            self.target_hand,
        )
        self.relaxed = Hand(
            self.base["original"],
            cv2.imread(str(src / "body-front-hand-matte.png"), 0),
            self.neutral_hand,
        )
        self.scale = float(
            np.clip(
                np.linalg.norm(self.neutral_hand[9] - self.neutral_hand[0])
                / np.linalg.norm(self.target_hand[9] - self.target_hand[0]),
                0.84,
                1.16,
            )
        )
        # The actual intermediate camera views reveal the palm and curled
        # fingers which neither the resting nor final exposure can describe.
        # Keep all available same-identity exposures in camera roll order.
        self.plates = [(0.0, self.relaxed, "body-front")]
        for key, name in [
            (0.24, f"quarter-{gesture}"),
            (0.47, f"mid-{gesture}"),
            (0.76, f"upper-{gesture}"),
        ]:
            mask = src / (name + "-hand-matte.png")
            if not mask.is_file():
                continue
            intermediate = read_npz(reg / (name + ".npz"))
            points = read_points(src / (name + "-hand.json"))
            self.plates.append(
                (
                    key,
                    Hand(intermediate["original"], cv2.imread(str(mask), 0), points),
                    name,
                )
            )
        self.plates.append((1.0, self.hand, gesture))
        self.mattes(
            cv2.imread(str(src / "arm-matte.png"), 0),
            cv2.imread(str(src / "body-front-hand-matte.png"), 0),
        )
        ranged = (101 if gesture == "wave" else 95) + 2 * (self.order % 3)
        self.frames = ranged
        self.face = self.base["face"]
        self.pelvis = self.joints[[23, 24]].mean(0)
        self.collar = self.joints[[11, 12]].mean(0)
        self.neck = self.collar + np.array([0, -9.0])
        self.gaze_field = np.zeros((H, W), "float32")
        if len(self.face) >= 478:
            for left, right, iris, top, bottom in [
                (33, 133, 468, 159, 145),
                (362, 263, 473, 386, 374),
            ]:
                lo, hi = sorted((self.face[left, 0], self.face[right, 0]))
                center = self.face[iris]
                duration = min(2.4, 0.23 * (hi - lo))
                mid = np.clip(center[0] - duration, lo + 1, hi - 1)
                along = np.minimum((XX - lo) / (mid - lo), (hi - XX) / (hi - mid)).clip(0, 1)
                vr = max(1.35, abs(self.face[bottom, 1] - self.face[top, 1]) * 0.65)
                vertical = smooth((vr + 0.65 - abs(YY - center[1])) / 1.1)
                self.gaze_field += duration * along * vertical
        nose = self.face[1]
        mid = self.face[[234, 454]].mean(0)
        fw = np.linalg.norm(self.face[234] - self.face[454])
        fh = np.linalg.norm(self.face[10] - self.face[152])
        # A small yaw produces parallax at the nose and near cheek; it does not
        # stretch the neck or shift the shoulders with the skull.
        radius = ((XX - mid[0]) / (fw * 0.67)) ** 2 + ((YY - mid[1]) / (fh * 0.58)) ** 2
        self.head_parallax = (
            np.exp(-2.1 * radius) * 2.85
            + np.exp(
                -(
                    ((XX - nose[0]) / max(3.0, fw * 0.20)) ** 2
                    + ((YY - nose[1]) / max(3.0, fh * 0.22)) ** 2
                )
            )
            * 1.5
        )

    def mattes(self, raw, neutralhand):
        s, e, w = self.s, self.e, self.w
        side = np.interp(
            np.arange(H),
            [s[1] - 32, s[1], e[1], w[1], w[1] + 48],
            [s[0], s[0], e[0], w[0], self.neutral_hand[12, 0]],
        )
        radius = self.span * np.interp(
            np.arange(H),
            [s[1] - 28, s[1], e[1], w[1], w[1] + 45],
            [0.16, 0.206, 0.152, 0.125, 0.16],
        )
        region = raw.copy()
        # Adjacent panels of the same jacket can be indistinguishable to a
        # clothing segmenter. Keep the photographed, traced inner sleeve seam;
        # pixels on its torso side stay attached to the actual body.
        seam = self.root / "arm-sources" / self.actor / "sleeve-seam.json"
        if seam.exists():
            traced = json.loads(seam.read_text())
            if traced["source_sha256"] != self.base["source_sha256"].item():
                raise ValueError(f"Sleeve seam belongs to a different neutral photograph: {seam}")
            coordinates = np.asarray(traced["points"], dtype=float)
            edge = np.interp(YY[:, 0], coordinates[:, 1], coordinates[:, 0])
            support = np.clip(edge[:, None] - XX + 0.5, 0, 1)
            rows = (YY[:, 0] >= coordinates[0, 1]) & (YY[:, 0] <= coordinates[-1, 1])
            region[rows] = np.rint(region[rows] * support[rows]).astype("uint8")
        # Prune isolated torso pixels selected by the initial sleeve prompt.
        region[XX > side[:, None] + radius[:, None]] = 0
        # The rigid sleeve starts at the acromion. A SAM clothing mask also
        # contains part of Doyun's piped lapel; the medial collar belongs to the
        # moving chest, not the arm, so keep it on the original body exposure.
        fixed = (YY < s[1] + 23) & (XX > s[0] - 2 + 0.32 * (YY - s[1]))
        region[fixed] = 0
        region = np.maximum(region, neutralhand)
        n, labels, stats, _ = cv2.connectedComponentsWithStats(np.uint8(region > 70))
        if n > 1:
            keep = labels == np.argmax(stats[1:, cv2.CC_STAT_AREA]) + 1
            region = np.uint8(region * cv2.dilate(keep.astype("uint8"), np.ones((3, 3), "uint8")))
        # Remove both components even when a bright white cuff separates the
        # blazer from the photographed hand by several raster rows.
        region = np.maximum(region, neutralhand)
        bridge = cv2.morphologyEx(
            region,
            cv2.MORPH_CLOSE,
            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)),
        )
        region = np.maximum(region, np.minimum(bridge, self.base["alpha"]))
        self.arm_alpha = cv2.GaussianBlur(region.astype("float32") / 255, (3, 3), 0.45)
        # Reconstruct the hidden narrow strip of torso from this same exposure.
        # Leave the original body pixels outside the arm silhouette untouched.
        bodyedge = np.interp(
            np.arange(H),
            [s[1] - 25, s[1], e[1], w[1], w[1] + 20],
            [
                s[0] + 5,
                s[0] - 1,
                s[0] + 0.055 * self.span,
                s[0] + 0.12 * self.span,
                s[0] + 0.16 * self.span,
            ],
        )
        sidebody = smooth((XX - bodyedge[:, None] + 1) / 4)
        donorx = np.maximum(
            XX,
            np.ceil(bodyedge[:, None] + 7 + np.maximum(0, bodyedge[:, None] - XX) * 0.14),
        )
        donor = cv2.remap(
            self.image,
            np.stack([np.float32(donorx), YY], axis=-1),
            None,
            cv2.INTER_LINEAR,
        )
        inbody = np.linalg.norm(donor.astype(float) - self.background.astype(float), axis=-1) > 10
        sidebody *= inbody
        # A removed dangling palm is entirely in front of the backdrop when its
        # inboard edge has not reached the trouser/skirt. Sampling its own skin
        # or cuff to reconstruct that hidden background creates a third hand.
        handzone = cv2.dilate(neutralhand, np.ones((11, 11), "uint8")) > 8
        sidebody[handzone & (XX < bodyedge[:, None] + 2)] = 0
        replacement = blend(self.background, donor, sidebody)
        erase = cv2.GaussianBlur(
            cv2.dilate(region, np.ones((5, 5), "uint8")).astype("float32") / 255,
            (3, 3),
            0.6,
        )
        # Keep the original shoulder cap at the top of the sleeve connected to
        # the chest. This covers the stable armhole over the rotating humerus.
        erase *= smooth((YY - (s[1] - 1)) / 21)
        self.rest = blend(self.image, replacement, erase)
        # The cap and cuff use one texture, with forearm in front of upper arm
        # during flexion. Rounded elbow cross sections prevent a detached flap.
        alongupper = (GRID - e) @ unit(e - s)
        alongfore = (GRID - e) @ unit(w - e)
        radius = np.linalg.norm(GRID - e, axis=-1)
        elbowcap = 1 - smooth((radius - self.span * 0.106) / 3.2)
        base = self.arm_alpha
        wristaxis = unit(w - e)
        below = (GRID - w) @ wristaxis
        # Keep the photographed cuff up to the true wrist seam; layer the palm over it.
        hem = 1 - smooth((below - 1.8) / 2.6)
        self.upper_matte = (
            base
            * smooth((YY - (s[1] - 1)) / 19)
            * np.maximum(1 - smooth((alongupper + 0.5) / 2), elbowcap)
        )
        self.fore_matte = (
            base
            * hem
            * (1 - cv2.dilate(neutralhand, np.ones((3, 3), "uint8")).astype("float32") / 255)
            * np.maximum(smooth((alongfore + 1.5) / 2), elbowcap)
        )
        self.upper_matte = self.upper_matte.astype("float32")
        self.fore_matte = self.fore_matte.astype("float32")
        self.radius = float(
            np.clip(
                np.linalg.norm(self.neutral_hand[9] - self.neutral_hand[0]) * 0.144,
                2.6,
                4.3,
            )
        )

    def kinematics(self, t):
        end = (self.frames - 1) / 30
        wave = self.gesture == "wave"
        peak = 1.27 if wave else 1.12
        hold = 1.97 if wave else 1.77
        shoulder = phase(t, 0.09, peak - 0.15, hold + 0.12, end - 0.22)
        elbow = phase(t, 0.14, peak - 0.05, hold + 0.06, end - 0.19)
        fore = phase(t, 0.20, peak + 0.06, hold - 0.01, end - 0.14)
        fingers = phase(t, 0.49, peak + 0.17, hold - 0.02, end - 0.24)
        gaze = phase(t, 0.035, 0.58, hold + 0.1, end - 0.37)
        step = phase(t, 0.02, 1.0, end - 0.88, end - 0.05)
        # The actor shifts slightly into the opposite leg before the hand peaks.
        body = DEG * (1.24 + 0.16 * (self.order % 3)) * shoulder
        head = DEG * (-3.8 if wave else -6.3) * gaze
        breath = np.sin(2 * np.pi * t / end) * 1.05 * step

        def trans(pt):
            return self.pelvis + rot(body) @ (pt - self.pelvis) + np.array([0, -breath])

        s = trans(self.s) + [-1.0 * shoulder, -3.4 * shoulder]
        js = self.target["joints"]
        ta = angle(js[14] - js[12])
        ta = np.clip(ta, DEG * 101, DEG * (132 if wave else 139))
        fa = angle(self.target_hand[0] - js[14])
        while fa < self.fore_angle:
            fa += 2 * np.pi
        fa = np.clip(fa, DEG * (246 if wave else 174), DEG * (284 if wave else 212))
        ua = self.upper_angle + wrap(ta - self.upper_angle) * elbow + body
        foreangle = self.fore_angle + (fa - self.fore_angle) * fore + body
        sway = 0.0
        if wave:
            weight = phase(t, peak - 0.04, peak + 0.18, hold + 0.13, hold + 0.51)
            sway = np.sin((t - peak + 0.03) * 2 * np.pi * 1.65) * weight
            foreangle += DEG * 2.5 * sway
        # True 3D lengths remain fixed; depth excursion supplies modest,
        # bounded photographic foreshortening on the camera plane.
        uf = 1 - 0.038 * elbow
        ff = 1 - (0.075 if wave else 0.055) * fore
        e = s + direction(ua) * self.upper * uf
        w = e + direction(foreangle) * self.fore * ff
        uz = self.upper * np.sqrt(max(0, 1 - uf * uf))
        fz = self.fore * np.sqrt(max(0, 1 - ff * ff))
        targetangle = self.hand.src_axis
        while targetangle < self.rest_hand_angle:
            targetangle += 2 * np.pi
        if targetangle - self.rest_hand_angle > np.pi * 1.42:
            targetangle -= 2 * np.pi
        theta = (
            self.rest_hand_angle
            + (targetangle - self.rest_hand_angle) * fore
            + DEG * (12.5 if wave else 0) * sway
            + body
        )
        # The distal hand settles roughly two shutters after the elbow.
        return s, e, w, uz, fz, theta, fingers, body, head, breath, gaze, shoulder

    def body_frame(self, body, head, breath, gaze, shoulder):
        # Inverse camera warp independently pivots pelvis and skull; feet remain
        # at the same pixels. No global body or neck scale is animated.
        knee = self.joints[[25, 26], 1].mean()
        upper = smooth((knee - YY) / (knee - self.collar[1]))
        headmask = smooth((self.collar[1] + 9 - YY) / 29)
        ax = -body * upper
        ca = np.cos(ax)
        sa = np.sin(ax)
        dx = XX - self.pelvis[0]
        dy = YY - self.pelvis[1] + breath * upper
        x = self.pelvis[0] + ca * dx - sa * dy
        y = self.pelvis[1] + sa * dx + ca * dy
        ax = -head * headmask
        ca = np.cos(ax)
        sa = np.sin(ax)
        dx = x - self.neck[0]
        dy = y - self.neck[1]
        x = (
            self.neck[0]
            + ca * dx
            - sa * dy
            + gaze * self.head_parallax * (0.8 if self.gesture == "wave" else 1.12)
        )
        y = self.neck[1] + sa * dx + ca * dy
        active_should = np.exp(-(((XX - self.s[0]) / 30) ** 2 + ((YY - self.s[1]) / 33) ** 2))
        x += shoulder * active_should
        y += 3.4 * shoulder * active_should
        eye_delta = cv2.remap(
            self.gaze_field, np.float32(np.dstack([x, y])), None, cv2.INTER_LINEAR
        )
        x += gaze * eye_delta * (1.05 if self.gesture == "point" else 0.58)

        return cv2.remap(
            self.rest,
            np.float32(np.dstack([x, y])),
            None,
            cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_REPLICATE,
        )

    def adjacent_hands(self, opening):
        for first, second in zip(self.plates, self.plates[1:]):
            if opening <= second[0]:
                return (
                    first[1],
                    second[1],
                    float(np.clip((opening - first[0]) / (second[0] - first[0]), 0, 1)),
                )
        return self.plates[-2][1], self.plates[-1][1], 1.0

    def finger_pose(self, wrist, theta, opening, t):
        # Within a measured palm-roll interval, ray rotations need only bridge
        # neighboring real photographed poses. Preserve reaching finger order.
        side, front, amount = self.adjacent_hands(opening)

        def local(hand):
            scale = np.clip(
                np.linalg.norm(self.neutral_hand[9] - self.neutral_hand[0])
                / np.linalg.norm(hand.joints[9] - hand.joints[0]),
                0.84,
                1.16,
            )
            return (hand.joints - hand.joints[0]) @ rot(-hand.src_axis).T * scale

        neutral = local(side)
        goal = local(front)
        travel = amount
        joints = np.zeros_like(neutral, dtype="float64")
        for n, start in enumerate((1, 5, 9, 13, 17)):
            delay = (
                [0.018, 0.048, 0.025, 0.044, 0.058]
                if self.gesture == "wave"
                else [0.055, 0.19, 0.035, 0.026, 0.018]
            )[n]
            amount = smooth((travel - delay) / (1 - delay))
            for seg in range(4):
                i = start + seg
                parent = 0 if seg == 0 else i - 1
                v0 = neutral[i] - neutral[parent]
                v1 = goal[i] - goal[parent]
                a0, a1 = angle(v0), angle(v1)
                # Tiny independent knuckle arrivals and a delayed extension at
                # the index DIP keep fingers from opening as a flat billboard.
                u = smooth((amount - 0.013 * seg) / (1 - 0.013 * seg))
                ang = a0 + wrap(a1 - a0) * u
                length = (1 - u) * np.linalg.norm(v0) + u * np.linalg.norm(v1)
                if self.gesture == "wave" and seg and 0.1 < u < 1:
                    ang += DEG * (0.7 + seg * 0.33) * np.sin(5 * t - n * 0.41) * np.sin(np.pi * u)
                joints[i] = joints[parent] + length * direction(ang)
        return joints @ rot(theta).T + wrist

    def render(self, frame):
        t = frame / 30
        s, e, w, uz, fz, handangle, opening, body, head, breath, gaze, shoulder = self.kinematics(t)
        digits = self.finger_pose(w, handangle, opening, t)
        # Tuck the proximal arm toward the chest to keep the entire moving hand
        # within the fixed camera gate. The forearm and fingers are transported
        # with that elbow; neither bone is shortened to force the hand on screen.
        clearance = 14.0
        short = max(0.0, clearance - (digits[:, 0].min() - 2.6))
        if short:
            direction0 = e - s
            delta = 1.1 * short
            dx = min(direction0[0] + delta, self.upper * 0.15)
            elen = np.linalg.norm(direction0)
            newe = s + np.array([dx, np.sqrt(max(1.0, elen**2 - dx**2))])
            move = newe - e
            e = newe
            w += move
            digits += move
        out = self.body_frame(body, head, breath, gaze, shoulder)
        # Skin the sleeve cap to the shoulder before the upper arm starts to
        # rotate. Its photographed top edge stays against the blazer neckline.
        upper = placement(self.s, self.e, s, e)
        translation = s - self.s
        inv = cv2.invertAffineTransform(upper)
        rigid = GRID @ inv[:, :2].T + inv[:, 2]
        cap = GRID - translation
        amount = smooth(((GRID - s) @ unit(e - s) + 3) / 36)[..., None]
        uv = np.float32(cap + (rigid - cap) * amount)
        upper_alpha = cv2.remap(self.upper_matte, uv, None, cv2.INTER_LINEAR)
        upper_color = cv2.remap(self.image, uv, None, cv2.INTER_LINEAR)
        out = blend(out, upper_color, upper_alpha)

        side_hand, front_hand, local_phase = self.adjacent_hands(opening)
        verts0 = side_hand.retarget(digits)
        verts1 = front_hand.retarget(digits)
        points = np.vstack([digits, verts0, verts1, w - unit(w - e) * 14])
        lo = np.maximum(np.floor(points.min(0) - 8).astype(int), [0, 0])
        hi = np.minimum(np.ceil(points.max(0) + 9).astype(int), [W, H])
        crop = np.s_[lo[1] : hi[1], lo[0] : hi[0]]
        grid = GRID[crop]
        modeled, bridge = hand_surface(digits, e, self.radius, grid)
        if local_phase <= 0.50:
            donor = side_hand
            verts = verts0
            distance = local_phase * 2
        else:
            donor = front_hand
            verts = verts1
            distance = (1 - local_phase) * 2
        sharp, photographic_alpha, diffuse = donor.sample(verts, digits, (lo, hi))
        # Interpolate the implicit boundary only where fingers uncover new
        # surfaces. At the recorded intermediate wrist-roll angle (including
        # during ascent and release), use that actual unoccluded camera image.
        contour_mix = smooth((distance - 0.30) / 0.64)
        if contour_mix < 0.001:
            silhouette = distance_field(photographic_alpha)
        else:
            silhouette = (
                distance_field(photographic_alpha) * (1 - contour_mix) + modeled * contour_mix
            )
        # Retain camera texture and finger creases across the full gesture.
        # Hidden texels use a local diffuse estimate from that same photo.
        triangle_coverage = smooth((photographic_alpha - 0.30) / 0.45)
        diffuse_weight = contour_mix * (0.18 + 0.65 * (1 - triangle_coverage))
        tex = blend(sharp, diffuse, diffuse_weight)
        if 0.27 < local_phase < 0.73:
            # Two calibrated observations give the low-frequency skin radiance
            # at this *one* shutter-time surface. One donor supplies fine creases.
            # This never overlays silhouettes or leaves two wrist/hand edges.
            peer = front_hand if local_phase <= 0.5 else side_hand
            peer_vertices = verts1 if local_phase <= 0.5 else verts0
            _, _, peer_diffuse = peer.sample(peer_vertices, digits, (lo, hi))
            u = float(smooth((local_phase - 0.27) / 0.46))
            other_weight = u if local_phase <= 0.5 else 1 - u
            texture = tex.astype("float32") + other_weight * (
                peer_diffuse.astype("float32") - diffuse
            )
            tex = np.uint8(texture.clip(0, 255))
        tissue = np.clip(bridge + 0.5, 0, 1).astype("float32")
        out[crop] = blend(out[crop], tex, tissue)
        mat = placement(self.e, self.w, e, w)
        fore_alpha = cv2.warpAffine(self.fore_matte, mat, (W, H), flags=cv2.INTER_LINEAR)
        fore_color = cv2.warpAffine(self.image, mat, (W, H), flags=cv2.INTER_LINEAR)
        out = blend(out, fore_color, fore_alpha)
        alpha = np.clip(silhouette + 0.5, 0, 1).astype("float32")
        out[crop] = blend(out[crop], tex, alpha)
        if t <= 0.075 or (self.frames - 1 - frame) / 30 <= 0.075:
            out = self.image.copy()
        return out, {
            "frame": frame,
            "shoulder": [float(s[0]), float(s[1]), 0.0],
            "elbow": [float(e[0]), float(e[1]), float(uz)],
            "wrist": [float(w[0]), float(w[1]), float(uz + fz)],
            "hand_points": digits.round(3).tolist(),
        }


def encode(root, actor, gesture):
    take = Take(root, actor, gesture)
    folder = root / "video" / actor
    folder.mkdir(parents=True, exist_ok=True)
    stats = root / "arm-evidence" / actor
    stats.mkdir(parents=True, exist_ok=True)
    final = folder / (gesture + ".mp4")
    with tempfile.NamedTemporaryFile(dir=folder, suffix=".mp4", delete=False) as tmp:
        path = Path(tmp.name)
    command = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-s",
        f"{W}x{H}",
        "-r",
        "30",
        "-i",
        "-",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "16",
        "-threads",
        "2",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(path),
    ]
    proc = subprocess.Popen(command, stdin=subprocess.PIPE)
    records = []
    try:
        for frame in range(take.frames):
            im, row = take.render(frame)
            proc.stdin.write(im.tobytes())
            records.append(row)
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("FFmpeg could not finish arm motion")
        path.replace(final)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        path.unlink(missing_ok=True)
    joints = np.array([[r[k] for k in ("shoulder", "elbow", "wrist")] for r in records])
    lengths = np.linalg.norm(np.diff(joints, axis=1), axis=-1)
    evidence = {
        "actor": actor,
        "action": gesture,
        "frames": take.frames,
        "fps": 30,
        "width": W,
        "height": H,
        "engine": "30 Hz articulated photographic surfaces, one exposure sampled per visible surface",
        "source_photos": {
            name + ".png": hashlib.sha256(
                (root / "refs" / actor / (name + ".png")).read_bytes()
            ).hexdigest()
            for _, _, name in take.plates
        },
        "matte_sha256": {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted((root / "arm-sources" / actor).iterdir())
            if path.name in ("arm-matte.png", "sleeve-seam.json")
            or path.name.removesuffix("-hand-matte.png") in {n for _, _, n in take.plates}
        },
        "video_sha256": hashlib.sha256(final.read_bytes()).hexdigest(),
        "upper_arm_range_3d_px": lengths[:, 0].max().item() - lengths[:, 0].min().item(),
        "forearm_range_3d_px": lengths[:, 1].max().item() - lengths[:, 1].min().item(),
        "joints": records,
    }
    (stats / (gesture + ".json")).write_text(json.dumps(evidence, separators=(",", ":")) + "\n")
    print(actor, gesture, take.frames, evidence["video_sha256"], flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("actor", choices=ACTORS)
    cli.add_argument("actions", nargs="+", choices=["wave", "point"])
    args = cli.parse_args()
    for action in args.actions:
        encode(args.root, args.actor, action)
