"""Render a full photographic arm on a fixed-length skeleton at each 60 Hz shutter.

Every moving exposure samples its own skeleton and overlapping photographic
surfaces. The locked camera uses no neighbouring video frames.
"""

import argparse
import hashlib
import json
import math
import subprocess
import tempfile
from pathlib import Path
from typing import NamedTuple

import cv2
import numpy as np
from photo_sampling import Photograph
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import distance_transform_edt, gaussian_filter1d, maximum_filter1d
from scipy.spatial import Delaunay
from scipy.spatial.transform import Rotation, RotationSpline

cv2.setNumThreads(1)
W, H = 384, 640
YY, XX = np.mgrid[:H, :W].astype("float32")
GRID = np.stack([XX, YY], axis=-1)
ACTORS = ["hana", "isol", "seorin", "doyun", "jihu", "hyeonu"]
DEG = np.pi / 180
FPS = 60


class GestureTiming(NamedTuple):
    reach: float
    linger: float
    lower: float
    swing: float
    wrist_degrees: float
    lean_degrees: float


# Measured seconds for preparing, greeting/indicating and landing. The swing
# period is independent of the reach: changing the hand never speeds up the eyes.
DIRECTION = {
    "hana": GestureTiming(1.16, 0.92, 1.25, 0.55, 13.5, 1.10),
    "isol": GestureTiming(1.27, 0.85, 1.28, 0.62, 11.8, 1.25),
    "seorin": GestureTiming(1.40, 0.73, 1.33, 0.68, 8.0, 0.95),
    "doyun": GestureTiming(1.19, 0.79, 1.21, 0.57, 12.2, 1.42),
    "jihu": GestureTiming(1.33, 0.93, 1.35, 0.65, 10.4, 1.29),
    "hyeonu": GestureTiming(1.38, 0.78, 1.38, 0.72, 7.7, 1.06),
}


def unit(v):
    return np.asarray(v) / max(1e-7, np.linalg.norm(v))


def rot(a):
    return np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])


def angle(v):
    return math.atan2(v[1], v[0])


def ease(t):
    t = np.clip(t, 0, 1)
    return t * t * t * (10 + t * (-15 + 6 * t))


def phase(t, start, peak, hold, end):
    return float(ease((t - start) / (peak - start)) * (1 - ease((t - hold) / (end - hold))))


def read_npz(path):
    with np.load(path) as f:
        return {k: f[k] for k in f.files}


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
    def __init__(self, photograph, alpha, points):
        self.photograph = photograph
        image = photograph.sample(GRID)
        self.alpha = alpha.astype("float32") / 255
        self.signed_alpha = distance_field(self.alpha)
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
        self.bone_positions = np.column_stack(
            [
                np.clip(
                    ((self.verts - points[a]) @ (points[b] - points[a]))
                    / max(np.sum((points[b] - points[a]) ** 2), 1e-6),
                    0,
                    1,
                )
                for a, b in self.bones
            ]
        )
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

    def sample(self, dest, joints, depth, box):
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
        # Depth-test self-overlapping fingers. The old 2D mesh order changed
        # the visible nail/knuckle when triangles crossed during palm roll.
        start, end = np.asarray(self.bones).T
        vertex_z = np.sum(
            self.weights * (depth[start] + self.bone_positions * (depth[end] - depth[start])),
            axis=1,
        )
        z_buffer = np.full(grid.shape[:2], np.inf)
        for ti in self.tris:
            tri = np.float32(dest[ti])
            minp = np.maximum(np.floor(tri.min(0) - 1).astype(int), lo)
            maxp = np.minimum(np.ceil(tri.max(0) + 2).astype(int), hi)
            if (maxp <= minp).any():
                continue
            area = np.s_[minp[1] - lo[1] : maxp[1] - lo[1], minp[0] - lo[0] : maxp[0] - lo[0]]
            # Sample at the actual subpixel triangle, rather than assigning an
            # overfilled edge pixel a different triangle's extrapolated UV.
            a, b = tri[1] - tri[0], tri[2] - tri[0]
            determinant = a[0] * b[1] - a[1] * b[0]
            if abs(determinant) < 0.01:
                continue
            delta = grid[area] - tri[0]
            u = (delta[..., 0] * b[1] - delta[..., 1] * b[0]) / determinant
            v = (a[0] * delta[..., 1] - a[1] * delta[..., 0]) / determinant
            keep = (u >= -1e-5) & (v >= -1e-5) & (u + v <= 1.00001)
            original = self.verts[ti]
            uv = (
                original[0]
                + u[..., None] * (original[1] - original[0])
                + v[..., None] * (original[2] - original[0])
            )
            x = np.clip(np.rint(uv[..., 0]).astype(int), 0, W - 1)
            y = np.clip(np.rint(uv[..., 1]).astype(int), 0, H - 1)
            depth0, depth1, depth2 = vertex_z[ti]
            z = depth0 + u * (depth1 - depth0) + v * (depth2 - depth0)
            # The photo's empty UVs cannot occlude a visible finger behind it.
            z += np.where(self.alpha[y, x] > 0.12, 0.0, 1000.0)
            keep &= z < z_buffer[area]
            direct[area][keep] = uv[keep]
            z_buffer[area][keep] = z[keep]
        alpha = cv2.remap(self.alpha, direct, None, cv2.INTER_LINEAR)
        boundary = cv2.remap(self.signed_alpha, direct, None, cv2.INTER_LINEAR, borderValue=-12)

        sharp = cv2.remap(
            self.opaque_texture,
            coords,
            None,
            cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_REPLICATE,
        )
        # A whole-body matte underestimates fingertips. For directly observed
        # UVs retain the original photograph's nails, highlights and creases.
        recorded = self.photograph.sample(direct)
        sharp = blend(sharp, recorded, smooth((alpha - 0.50) / 0.37))
        diffuse = np.uint8(np.clip(radiance / np.maximum(total[..., None], 1e-12), 0, 255))
        return sharp, alpha, diffuse, boundary


def distance_field(matte):
    binary = np.uint8(matte >= 0.50)
    inside = cv2.distanceTransform(binary, cv2.DIST_L2, 5)
    outside = cv2.distanceTransform(1 - binary, cv2.DIST_L2, 5)
    signed = np.where(binary, inside - 0.5, 0.5 - outside)
    edge = (matte > 0.0) & (matte < 1.0) & (np.abs(signed) <= 0.5)
    signed[edge] = matte[edge] - 0.5
    return signed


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
        hull = cv2.convexHull(np.float32(pts), clockwise=False).reshape(-1, 2)
        distance = np.full(grid.shape[:2], np.inf)
        inside = np.ones(grid.shape[:2], bool)
        for a, b in zip(hull, np.roll(hull, -1, axis=0)):
            edge = b - a
            delta = grid - a
            inside &= edge[0] * delta[..., 1] - edge[1] * delta[..., 0] >= 0
            distance = np.minimum(distance, segment_distance(grid, a, b))
        return np.where(inside, distance, -distance)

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
    # The palm still presents its lateral thickness when the metacarpals
    # line up in the camera. Never let a laterally viewed hand collapse flat.
    palm = np.maximum(palm, radius * 1.45 - segment_distance(grid, wrist, joints[9]))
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
        self.sensor = Photograph(root, actor, "body-front", self.base)
        self.hand = Hand(
            Photograph(root, actor, gesture, self.target),
            cv2.imread(str(src / (gesture + "-hand-matte.png")), 0),
            self.target_hand,
        )
        self.relaxed = Hand(
            self.sensor,
            cv2.imread(str(src / "body-front-hand-matte.png"), 0),
            self.neutral_hand,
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
                    Hand(
                        Photograph(root, actor, name, intermediate),
                        cv2.imread(str(mask), 0),
                        points,
                    ),
                    name,
                )
            )
        self.plates.append((1.0, self.hand, gesture))
        self.source_names = [name for _, _, name in self.plates]
        # Lift from the actor's photographed elbow plane. The forearm points
        # towards the lens halfway up. Its projected length can get very short
        # while the actual bone length stays constant.
        directions = []
        self.sleeves = []
        for key, plate, name in self.plates:
            photo = self.base if name == "body-front" else read_npz(reg / (name + ".npz"))
            shoulder, elbow = photo["joints"][[12, 14]]
            if name == "body-front":
                self.sleeves.append((key, None, None, (shoulder, elbow, plate.joints[0])))
            else:
                source_mask = Path(__file__).with_name("arm-plates") / actor / (name + ".png")
                observed = cv2.imread(str(source_mask), cv2.IMREAD_GRAYSCALE)
                if observed is None:
                    raise FileNotFoundError(source_mask)
                observed = (observed > 127) & (plate.alpha < 0.12)
                interior = cv2.erode(observed.astype("uint8"), np.ones((3, 3), "uint8"))
                confidence = cv2.GaussianBlur(interior.astype("float32"), (5, 5), 0.9)
                self.sleeves.append(
                    (
                        key,
                        plate.photograph,
                        confidence,
                        (shoulder, elbow, plate.joints[0]),
                    )
                )
            measured = (elbow - shoulder, plate.joints[0] - elbow)
            segments = []
            for xy, length in zip(measured, (self.upper, self.fore)):
                planar = xy / length
                planar /= max(1.0, np.linalg.norm(planar))
                depth = math.sqrt(max(0, 1 - planar @ planar))
                segments.append([*planar, depth])
            directions.append(segments)
        # Some photographed auxiliary "quarter" poses actually point farther
        # toward the camera than the finish. Use the measured pitch to order
        # useful views and discard duplicates/out-of-arc observations.
        angles = np.array([math.atan2(-v[1][1], v[1][2]) for v in directions])
        progress = (angles - angles[0]) / (angles[-1] - angles[0])
        primary = [
            i
            for i, (_, _, name) in enumerate(self.plates)
            if name in ("body-front", "mid-" + gesture, gesture)
        ]
        primary_keys = np.array([0.0, np.clip(progress[primary[1]], 0.27, 0.73), 1.0])
        self.joint_path = PchipInterpolator(primary_keys, np.asarray(directions)[primary], axis=0)
        self.palm_path = PchipInterpolator(
            primary_keys,
            np.unwrap([self.plates[i][1].src_axis for i in primary]),
        )
        keep = {i: key for i, key in zip(primary, primary_keys)}
        for i, key in enumerate(progress):
            if (
                i not in keep
                and 0.12 < key < 0.88
                and min(abs(key - v) for v in keep.values()) > 0.11
            ):
                keep[i] = key
        observations = sorted(keep.items(), key=lambda pair: pair[1])
        self.plates = [(key, *self.plates[i][1:]) for i, key in observations]
        self.sleeves = [(key, *self.sleeves[i][1:]) for i, key in observations]
        self.mattes(
            cv2.imread(str(src / "arm-matte.png"), 0),
            cv2.imread(str(src / "body-front-hand-matte.png"), 0),
        )
        timing = DIRECTION[actor]
        self.peak = timing.reach - (0.12 if gesture == "point" else 0)
        self.release = self.peak + timing.linger - (0.06 if gesture == "point" else 0)
        self.frames = round((self.release + timing.lower) * FPS) + 1
        self.neutral_detail = None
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

        # Recover the plane of the photographed metacarpals in three
        # dimensions. Interpolating independent screen-space finger angles
        # collapsed an edge-on turning palm to a thin blade within 2–3 frames.
        parents = np.arange(20).reshape(5, 4)
        parents[:, 0] = 0
        normals, local_rays, measured_lengths = [], [], []
        # These two quarter-pose photos keep the knuckles turned away longer
        # than a fit through neutral, middle and raised poses. The fitted
        # rotation missed by 52 degrees for Seorin and 28 degrees for Doyun.
        names = ["body-front", "mid-" + gesture, gesture]
        if (actor, gesture) in (("seorin", "point"), ("doyun", "wave")):
            names.append("quarter-" + gesture)
        primary_hands = [view for view in self.plates if view[2] in names]
        self.hand_views = [name for _, _, name in primary_hands]
        keys = [key for key, _, _ in primary_hands]
        for _, plate, name in primary_hands:
            info = json.loads(
                (
                    Path(__file__).with_name("arm-plates") / actor / (name + "-depth.json")
                ).read_text()
            )
            xyz = np.column_stack([plate.joints, info["depth"]])
            xyz -= xyz[0].copy()
            long = unit(xyz[9])
            across = xyz[17] - xyz[5]
            across = unit(across - long * (across @ long))
            basis = np.column_stack([across, long, np.cross(across, long)])
            normals.append(basis)
            bones = (xyz[1:] - xyz[parents.ravel()]) @ basis
            length = np.linalg.norm(bones, axis=1)
            local_rays.append(bones / np.maximum(length[:, None], 0.001))
            measured_lengths.append(length)
        self.palm_rotation = RotationSpline(keys, Rotation.from_matrix(normals))
        self.finger_directions = PchipInterpolator(keys, local_rays)
        self.phalanx_lengths = measured_lengths[0]
        # The index finishes pointing after the other fingers close.
        delay = (
            [0.02, 0.08, 0.04, 0.09, 0.13] if gesture == "wave" else [0.09, 0.29, 0.06, 0.04, 0.03]
        )
        self.finger_delay = np.repeat(delay, 4) + np.tile([0, 0.015, 0.03, 0.045], 5)
        self.poses = self.plan_take()

    def plan_take(self):
        # Plan the whole arc before filming. A reactive per-frame edge clamp
        # inverted the wrist's horizontal velocity the instant a finger met
        # the camera margin. The shoulder can instead start tucking in early.
        poses = []
        self.hand_depth = []
        needed = []
        for frame in range(self.frames):
            t = frame / FPS
            pose = self.kinematics(t)
            _s, _e, w, _, _, theta, opening, *_ = pose
            fingers, depth = self.finger_pose(w, theta, opening, t)
            self.hand_depth.append(depth)
            poses.append((pose, fingers))
            needed.append(max(0.0, 16.6 - fingers[:, 0].min()))
        # Each term contributing to the smoothed correction contains the
        # current required inset. The physical safety margin is preserved.
        lead = round(0.17 * FPS)
        envelope = maximum_filter1d(needed, 2 * lead + 1, mode="nearest")
        blocking = gaussian_filter1d(envelope, lead / 2.5, radius=lead, mode="nearest")
        self.blocking = blocking
        for (pose, fingers), inset in zip(poses, blocking):
            self.block_pose(pose, fingers, inset)
        return poses

    def block_pose(self, pose, fingers, inset):
        if inset <= 0:
            return
        s, e, w = pose[:3]
        shoulder_to_elbow = e - s
        dx = min(shoulder_to_elbow[0] + inset, self.upper * 0.15)
        elbow = s + [
            dx,
            np.sqrt(max(1.0, shoulder_to_elbow @ shoulder_to_elbow - dx * dx)),
        ]
        shift = elbow - e
        e[:] = elbow
        w += shift
        fingers += shift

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
        # Only the premultiplied subject residual follows the body. The studio
        # wall and floor are locked to the camera through the complete gesture.
        # Build a double-density subject texture from the source photograph.
        # Keep the recorded lighting and repaired underarm on the registered
        # stage, while the optical footprint resolves weave and hair subpixels.
        fine_size = (2 * W, 2 * H)

        def to_fine(array):
            return cv2.resize(array.astype(np.float32), fine_size, interpolation=cv2.INTER_LINEAR)

        subject = (self.base["alpha"] / 255.0) * (1.0 - erase)
        residual = self.rest.astype(np.float32) - self.background
        fine = self.sensor.fine.astype(np.float32) - to_fine(self.base["original"])
        self.rest_residual = np.int16(
            np.rint(to_fine(residual) + to_fine(subject)[..., None] * fine)
        )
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
        end = (self.frames - 1) / FPS
        wave = self.gesture == "wave"
        timing = DIRECTION[self.actor]
        peak, release = self.peak, self.release
        gaze = phase(t, 0.0, 0.33, release + 0.16, end - 0.21)
        head_turn = phase(t, 0.07, 0.68, release + 0.21, end - 0.09)
        shoulder = phase(t, 0.09, peak - 0.22, release + 0.13, end - 0.05)
        elbow = phase(t, 0.13, peak - 0.07, release + 0.12, end - 0.12)
        fore = phase(t, 0.20, peak + 0.06, release + 0.02, end - 0.10)
        wrist_turn = phase(t, 0.24, peak + 0.12, release - 0.02, end - 0.08)
        fingers = phase(t, 0.34 if wave else 0.43, peak + 0.20, release - 0.01, end - 0.18)
        support = phase(t, 0.02, peak - 0.27, release + 0.03, end - 0.03)
        gather = phase(t, 0.04, 0.32, 0.33, 0.74)
        land = phase(t, release + 0.05, release + 0.46, release + 0.47, end - 0.06)
        # Loading the opposite leg, then transferring the rib cage over it,
        # allows the hand to return on a lower arc than the outbound path.
        body = DEG * timing.lean_degrees * (support - 0.24 * gather - 0.32 * land)
        head = DEG * (-2.9 if wave else -4.7) * head_turn
        breath = 1.15 * math.sin(2 * np.pi * t / end) * support

        def trans(pt):
            return self.pelvis + rot(body) @ (pt - self.pelvis) + np.array([0, -breath])

        s = trans(self.s) + [-1.0 * shoulder, -3.4 * shoulder]
        upper_vector = unit(self.joint_path(elbow)[0])
        fore_vector = unit(self.joint_path(fore)[1])
        upper_turn = body + DEG * (-1.1 * gather - 2.5 * land)
        fore_turn = body + DEG * (1.8 * gather - 2.2 * land)
        palm_sweep = 0.0
        if wave:
            # The larger first presentation is followed by a softer rebound.
            # A delayed palm rolls farther than the supporting forearm.
            def flourish(delay):
                beat = (t - peak + 0.08 - delay) / timing.swing
                envelope = phase(beat, 0, 0.26, 1.12, 1.85)
                return (
                    math.sin(2 * np.pi * (beat - 0.09))
                    * envelope
                    * (1 - 0.40 * ease((beat - 0.40) / 1.0))
                )

            fore_turn += DEG * 2.9 * flourish(0)
            palm_sweep = DEG * timing.wrist_degrees * flourish(0.058)
        else:
            # Present the index, settle from its first extension and withdraw
            # from the target before the elbow begins its return.
            aim = phase(t, peak - 0.13, peak + 0.21, peak + 0.22, release + 0.20)
            settle = phase(t, peak + 0.13, peak + 0.39, release + 0.03, release + 0.43)
            fore_turn += DEG * (1.6 * aim - 1.2 * settle)
            palm_sweep = DEG * (1.3 * aim - 0.9 * settle)
        e = s + rot(upper_turn) @ upper_vector[:2] * self.upper
        w = e + rot(fore_turn) @ fore_vector[:2] * self.fore
        uz = self.upper * upper_vector[2]
        fz = self.fore * fore_vector[2]
        theta = float(self.palm_path(wrist_turn)) + palm_sweep + body
        # The distal hand settles roughly two shutters after the elbow.
        return (
            s,
            e,
            w,
            uz,
            fz,
            theta,
            fingers,
            body,
            head,
            breath,
            gaze,
            shoulder,
            elbow,
            fore,
        )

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
            + (head / (DEG * (-2.9 if self.gesture == "wave" else -4.7)))
            * self.head_parallax
            * (0.8 if self.gesture == "wave" else 1.12)
        )
        y = self.neck[1] + sa * dx + ca * dy
        active_should = np.exp(-(((XX - self.s[0]) / 30) ** 2 + ((YY - self.s[1]) / 33) ** 2))
        x += shoulder * active_should
        y += 3.4 * shoulder * active_should
        eye_delta = cv2.remap(
            self.gaze_field, np.float32(np.dstack([x, y])), None, cv2.INTER_LINEAR
        )
        x += gaze * eye_delta * (1.05 if self.gesture == "point" else 0.58)

        residual = cv2.remap(
            self.rest_residual,
            np.float32(np.dstack([x, y])) * 2 + 0.5,
            None,
            cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_REPLICATE,
        )
        return np.uint8((self.background + residual).clip(0, 255))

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
        # Continuous angular velocities through each measured camera pose.
        # Tendons delay distal joints slightly; all still meet at either rest.
        times = opening - self.finger_delay * opening * (1 - opening)
        turn = phase(
            t,
            0.24,
            self.peak + 0.12,
            self.release - 0.02,
            (self.frames - 1) / FPS - 0.08,
        )
        # All knuckles stay on one rolling palm; flexion of the index and
        # fingertips is delayed independently of that forearm pronation.
        times[::4] = turn
        rays = self.finger_directions(times)[np.arange(20), np.arange(20)]
        rays /= np.maximum(np.linalg.norm(rays, axis=1, keepdims=True), 1e-6)
        bones = self.palm_rotation(turn).apply(self.phalanx_lengths[:, None] * rays)
        joints = np.zeros((21, 3))
        joints[1:] = np.cumsum(bones.reshape(5, 4, 3), axis=1).reshape(20, 3)
        # Wrist articulation contributes a small in-plane sweep after the
        # forearm settles. Retain the photo's observed off-axis palm through roll.
        extra = theta - float(self.palm_path(turn))
        return joints[:, :2] @ rot(extra).T + wrist, joints[:, 2]

    def illuminate_sleeve(self, base, alpha, origin, end, progress, segment):
        # Resting fabric cannot be squeezed into a bent sleeve: the cuff turns
        # toward camera and a new set of folds becomes visible on the elbow.
        # Transport radiance from measured cloth into this frame's single
        # sleeve surface. Both samples share this skeleton and silhouette.
        indices = np.nonzero(alpha > 0.006)
        if not indices[0].size:
            return base
        box = tuple(slice(int(v.min()), int(v.max()) + 1) for v in indices)
        grid = GRID[box]
        source = base[box].astype("float32")
        for left, right in zip(self.sleeves, self.sleeves[1:]):
            if progress <= right[0] + 1e-8:
                break
        fraction = float(smooth((progress - left[0]) / (right[0] - left[0])))
        correction = np.zeros_like(source)
        for plate, weight in ((left, 1 - fraction), (right, fraction)):
            _, texture, valid, bones = plate
            if weight <= 1e-5 or texture is None:
                continue
            inv = placement(origin, end, bones[segment], bones[segment + 1])
            uv = np.float32(grid @ inv[:, :2].T + inv[:, 2])
            observed = texture.sample(uv)
            confidence = cv2.remap(valid, uv, None, cv2.INTER_LINEAR)
            correction += weight * confidence[..., None] * (observed - source)
        base[box] = np.uint8(np.rint(source + correction).clip(0, 255))
        return base

    def render(self, frame):
        t = frame / FPS
        pose, digits = self.poses[frame]
        image = self.exposure_sample(t, pose, digits, self.hand_depth[frame])
        if 0 < frame < self.frames - 1:
            speed = (
                np.max(np.linalg.norm(self.poses[frame + 1][1] - self.poses[frame - 1][1], axis=1))
                / 2
            )
            # A moving fingertip travels several pixels in a single 60 Hz
            # interval. Integrate a short camera exposure inside that interval.
            # Fade in the extra samples while subpixel movement is imperceptible.
            strength = float(smooth((speed - 1.0) / 1.3))
            if strength > 0:
                samples = []
                for sign in (-1, 1):
                    shutter = frame + sign * 0.18
                    when = shutter / FPS
                    subpose = self.kinematics(when)
                    fingers, depth = self.finger_pose(subpose[2], subpose[5], subpose[6], when)
                    inset = np.interp(
                        shutter,
                        (frame - 1, frame, frame + 1),
                        self.blocking[frame - 1 : frame + 2],
                    )
                    self.block_pose(subpose, fingers, inset)
                    samples.append(self.exposure_sample(when, subpose, fingers, depth))
                sides = cv2.addWeighted(samples[0], 0.5, samples[1], 0.5, 0)
                image = cv2.addWeighted(image, 1 - (5 / 9) * strength, sides, (5 / 9) * strength, 0)
        s, e, w, uz, fz, handangle, opening, body, head, _, gaze, *_ = pose
        return image, {
            "frame": frame,
            "seconds": round(t, 7),
            "gaze": round(gaze, 7),
            "skull_roll_rad": round(head, 7),
            "thorax_roll_rad": round(body, 7),
            "hand_roll_rad": round(handangle, 7),
            "finger_extension": round(opening, 7),
            "shoulder": [float(s[0]), float(s[1]), 0.0],
            "elbow": [float(e[0]), float(e[1]), float(uz)],
            "wrist": [float(w[0]), float(w[1]), float(uz + fz)],
            "hand_points": digits.round(3).tolist(),
            "hand_depth_from_wrist": self.hand_depth[frame].round(4).tolist(),
        }

    def exposure_sample(self, t, pose, digits, depth):
        (
            s,
            e,
            w,
            _uz,
            _fz,
            _handangle,
            opening,
            body,
            head,
            breath,
            gaze,
            shoulder,
            upper_phase,
            fore_phase,
        ) = pose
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
        upper_color = self.sensor.sample(uv)
        upper_color = self.illuminate_sleeve(upper_color, upper_alpha, s, e, upper_phase, 0)
        out = blend(out, upper_color, upper_alpha)

        turn = phase(
            t,
            0.24,
            self.peak + 0.12,
            self.release - 0.02,
            (self.frames - 1) / FPS - 0.08,
        )
        side_hand, front_hand, local_phase = self.adjacent_hands(0.72 * turn + 0.28 * opening)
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
        sharp, photographic_alpha, diffuse, observed_boundary = donor.sample(
            verts, digits, depth, (lo, hi)
        )
        # Interpolate the implicit boundary only where fingers uncover new
        # surfaces. At the recorded intermediate wrist-roll angle (including
        # during ascent and release), use that actual unoccluded camera image.
        contour_mix = smooth((distance - 0.30) / 0.64)
        if contour_mix < 0.001:
            silhouette = observed_boundary
        else:
            silhouette = observed_boundary * (1 - contour_mix) + modeled * contour_mix
        # Retain camera texture and finger creases across the full gesture.
        # Hidden texels use a local diffuse estimate from that same photo.
        triangle_coverage = smooth((photographic_alpha - 0.30) / 0.45)
        diffuse_weight = contour_mix * (0.18 + 0.65 * (1 - triangle_coverage))
        tex = blend(sharp, diffuse, diffuse_weight)
        if 0.27 < local_phase < 0.73:
            # The neighboring plate is registered onto the exact same finger
            # joints. Transport the crease and nail radiance continuously as a
            # knuckle turns into view. Only one anatomical contour is exposed.
            peer = front_hand if local_phase <= 0.5 else side_hand
            peer_vertices = verts1 if local_phase <= 0.5 else verts0
            peer_sharp, peer_alpha, peer_diffuse, _ = peer.sample(
                peer_vertices, digits, depth, (lo, hi)
            )
            coverage = smooth((peer_alpha - 0.30) / 0.45)
            peer_tex = blend(peer_sharp, peer_diffuse, contour_mix * (0.18 + 0.65 * (1 - coverage)))
            u = float(smooth((local_phase - 0.27) / 0.46))
            tex = cv2.addWeighted(
                tex,
                1 - (u if local_phase <= 0.5 else 1 - u),
                peer_tex,
                u if local_phase <= 0.5 else 1 - u,
                0,
            )
        tissue = np.clip(bridge + 0.5, 0, 1).astype("float32")
        out[crop] = blend(out[crop], tex, tissue)
        mat = placement(self.e, self.w, e, w)
        fore_alpha = cv2.warpAffine(self.fore_matte, mat, (W, H), flags=cv2.INTER_LINEAR)
        inverse = cv2.invertAffineTransform(mat)
        fore_color = self.sensor.sample(np.float32(GRID @ inverse[:, :2].T + inverse[:, 2]))
        fore_color = self.illuminate_sleeve(fore_color, fore_alpha, e, w, fore_phase, 1)
        out = blend(out, fore_color, fore_alpha)
        alpha = np.clip(silhouette + 0.5, 0, 1).astype("float32")
        out[crop] = blend(out[crop], tex, alpha)
        # Restore subpixel detail lost by resampling the neutral matte. Apply
        # the zero-pose residual only while hand and sleeve still coincide
        # with that source, so a stationary hand cannot ghost over the moving one.
        if self.neutral_detail is None:
            if t != 0:
                self.render(0)
            else:
                self.neutral_detail = self.image.astype("int16") - out
        excursion = max(np.linalg.norm(w - self.w), np.linalg.norm(e - self.e))
        if excursion < 1.5:
            neutral_weight = 1.0 - smooth(excursion / 1.5)
            out = np.uint8(np.rint(out + self.neutral_detail * neutral_weight).clip(0, 255))
        return out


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
        str(FPS),
        "-i",
        "-",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "14",
        "-g",
        str(FPS),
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
        "fps": FPS,
        "width": W,
        "height": H,
        "engine": "60 Hz articulated photos, depth-tested palm, measured sleeve, 2x optical sensor and within-shutter sampling",
        "source_photos": {
            name + ".png": hashlib.sha256(
                (root / "refs" / actor / (name + ".png")).read_bytes()
            ).hexdigest()
            for name in take.source_names
        },
        "matte_sha256": {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted((root / "arm-sources" / actor).iterdir())
            if path.name in ("arm-matte.png", "sleeve-seam.json")
            or path.name.removesuffix("-hand-matte.png") in take.source_names
            or path.name.removesuffix("-hand.json") in take.source_names
        },
        "hand_depth_sha256": {
            name: hashlib.sha256(
                (
                    Path(__file__).with_name("arm-plates") / actor / (name + "-depth.json")
                ).read_bytes()
            ).hexdigest()
            for name in take.hand_views
        },
        "cloth_matte_sha256": {
            name: hashlib.sha256(
                (Path(__file__).with_name("arm-plates") / actor / (name + ".png")).read_bytes()
            ).hexdigest()
            for _, _, name in take.plates
            if name != "body-front"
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
