"""Transport neighbouring full-body photographs through fixed material correspondences."""

import csv
import itertools
from pathlib import Path

import cv2
import numpy as np
from native_rig import H, W, ease
from performance import CAST, controls
from photo_sampling import Photograph
from scipy.spatial import cKDTree

Y, X = np.mgrid[:H, :W].astype(np.float32)
GRID = np.dstack((X, Y))
# Widely spaced landmarks on each rigid facial feature. Mouth and eyelids
# retain the photographed Korean expression donor within this surface.
FACE = [
    10,
    109,
    67,
    103,
    54,
    21,
    162,
    127,
    234,
    93,
    132,
    58,
    172,
    136,
    150,
    149,
    176,
    148,
    152,
    377,
    400,
    378,
    379,
    365,
    397,
    288,
    361,
    323,
    454,
    356,
    389,
    251,
    284,
    332,
    297,
    338,
    33,
    133,
    362,
    263,
    70,
    105,
    300,
    334,
    1,
    98,
    327,
    61,
    291,
    13,
    14,
    168,
    50,
    280,
]


def sample(img, uv):
    return cv2.remap(img, uv, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def correspond_materials(neutral, bent, mid, nominal, manual):
    """Locate the intermediate collar, hair tips, lapels and buttons in its actual exposure."""

    def gray(p):
        return cv2.cvtColor(p["data"]["original"], cv2.COLOR_BGR2GRAY)

    rest, end, between = [gray(p) for p in (neutral, bent, mid)]
    fitted = []
    for landmark in manual:
        a = np.float32([landmark["neutral_x"], landmark["neutral_y"]])
        b = np.float32([landmark["bent_x"], landmark["bent_y"]])
        if landmark["mid_x"] and landmark["mid_y"]:
            fitted.append((a, [float(landmark["mid_x"]), float(landmark["mid_y"])], b))
            continue
        center = a * (1 - nominal) + b * nominal
        x, y = np.rint(center).astype(int)
        half, radius = 5, 12
        patch = between[
            y - radius - half : y + radius + half + 1,
            x - radius - half : x + radius + half + 1,
        ]
        maps = []
        for image, xy in ((rest, a), (end, b)):
            u, v = np.rint(xy).astype(int)
            needle = image[v - half : v + half + 1, u - half : u + half + 1]
            maps.append(cv2.matchTemplate(patch, needle, cv2.TM_CCOEFF_NORMED))
        yy, xx = np.mgrid[-radius : radius + 1, -radius : radius + 1]
        score = np.maximum(*maps) + 0.35 * np.minimum(*maps) - 0.0015 * (xx**2 + yy**2)
        dy, dx = np.unravel_index(score.argmax(), score.shape)
        fitted.append((a, [x + dx - radius, y + dy - radius], b))
    return np.float32(fitted).transpose(1, 0, 2)


def outline(p):
    mat = p["data"]["alpha"]
    face, joints = p["head"]["face"], p["data"]["joints"]
    top = np.where(mat > 90)[0].min()
    levels = [
        top + 1,
        face[[33, 263], 1].mean(),
        face[152, 1],
        joints[[11, 12], 1].mean(),
        joints[[23, 24], 1].mean(),
        joints[[25, 26], 1].mean(),
        joints[[27, 28], 1].mean(),
    ]
    points = []
    for a, b in itertools.pairwise(levels):
        for u in np.linspace(0, 1, 5, endpoint=False):
            y = round(a + (b - a) * u)
            xs = np.where(mat[y] > 92)[0]
            if not len(xs):
                xs = np.array([min(face[:, 0]), max(face[:, 0])])
            points.extend(((xs.min(), y), (xs.max(), y)))
    static = [(x, y) for x in (-5, W + 5) for y in np.linspace(-5, H + 5, 9)]
    static += [(x, y) for y in (-5, H + 5) for x in np.linspace(0, W, 9)]
    return np.vstack((face[FACE], joints[11:33], p["fabric"], points, static)).astype(
        np.float32
    )


def ground(uv, pose, neutral):
    """Lock each photographed ankle to its resting camera position under the knee."""
    d = pose["data"]["joints"]
    rest = neutral["data"]["joints"]
    left, right = sorted([27, 28], key=lambda i: d[i, 0])
    middle = (d[left, 0] + d[right, 0]) * 0.5
    side = ease((uv[..., 0] - middle + 8) / 16)
    knee = d[[25, 26], 1].mean()
    heel = d[[27, 28], 1].mean()
    hip = d[[23, 24], 1].mean()
    near_knee = ease((uv[..., 1] - hip - 15) / max(30, knee - hip - 15))
    down = ease((uv[..., 1] - knee) / max(15, heel - knee - 10))

    def offset(l, r):
        return (rest[l] - d[l]) * (1 - side[..., None]) + (rest[r] - d[r]) * side[
            ..., None
        ]

    move = (
        offset(left - 2, right - 2) * (1 - down[..., None])
        + offset(left, right) * down[..., None]
    )
    return (uv + move * near_knee[..., None]).astype(np.float32)


class Segment:
    def __init__(self, rig, pair, neutral):
        self.rig = rig
        self.pair = pair
        j = neutral["data"]["joints"]
        knee, ankle = j[[25, 26], 1].mean(), j[[27, 28], 1].mean()
        # A standing bow keeps its soles on the floor. The observed cameras
        # disagree by several pixels about shoe width and the exact floor
        # contact. The trouser/shin surface is already grounded at both joints;
        # carry the original lower-leg and shoe exposure all the way to rest.
        self.floor = ease((Y - knee - 0.35 * (ankle - knee)) / (0.35 * (ankle - knee)))[
            ..., None
        ]
        a, b = pair
        mark_a, mark_b = a["marks"], b["marks"]
        center = (mark_a + mark_b) * 0.5
        # Moving least squares preserves affine neighbourhoods. A regular
        # camera lattice keeps a sparse collar/ear triangle from ever becoming
        # a screen-sized, sharp triangle of skin or background.
        ys = np.r_[np.arange(0, H, 3), H - 1]
        xs = np.r_[np.arange(0, W, 3), W - 1]
        xx, yy = np.meshgrid(xs, ys)
        self.g = np.dstack((xx, yy)).astype(np.float32)
        grid = self.g.reshape(-1, 2)
        d, idx = cKDTree(center).query(grid, k=18)
        wt = 1 / (d * d + 3.5) ** 1.55
        wt /= wt.sum(1, keepdims=True)
        n = center[idx]
        avg = (n * wt[..., None]).sum(1)
        dev = n - avg[:, None]
        cov = np.einsum("nki,nk,nkj->nij", dev, wt, dev)
        cov[:, 0, 0] += 3.0
        cov[:, 1, 1] += 3.0
        fact = np.linalg.solve(cov, (grid - avg)[..., None]).squeeze(-1)
        coeff = wt * (1 + np.einsum("nki,ni->nk", dev, fact))
        coeff = np.clip(coeff, -0.15, 1.0)
        coeff /= coeff.sum(1, keepdims=True)
        self.tri = self.triangles(*self.g.shape[:2])

        def dense(points):
            uv = grid + np.einsum("nk,nki->ni", coeff, (points - center)[idx])
            return self.raster(grid, uv)

        maps = [dense(m) for m in (mark_a, mark_b)]
        images = [
            sample(p["data"]["image"], uv) for p, uv in zip(pair, maps, strict=True)
        ]
        gray = [cv2.cvtColor(im, cv2.COLOR_BGR2GRAY) for im in images]
        flow = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
        flow.setFinestScale(0)
        f = [flow.calc(gray[i], gray[1 - i], None) for i in (0, 1)]
        coords = []
        for i in (0, 1):
            cycle = f[i] + sample(f[1 - i], GRID + f[i])
            trust = 1 - ease((np.linalg.norm(cycle, axis=2) - 1.25) / 4)
            # Register once in material space. Keep occluded hair/lapel pixels
            # owned by their photographed exposure rather than extrapolating
            # an unverified motion vector through an opaque neighbouring part.
            shift = cv2.GaussianBlur(
                np.clip(f[i], -11, 11) * trust[..., None], (5, 5), 0.9
            )
            coords.append(sample(maps[i], GRID - 0.5 * shift))
        # Both the moving camera position and source texture coordinates use
        # the same dense vertices. At each genuine photo key they cancel to
        # identity instead of leaving a distorted neckline in the key frame.
        self.src = [uv[yy, xx].reshape(-1, 2).copy() for uv in coords]
        self.pose = [
            ground(src, p, neutral) for src, p in zip(self.src, pair, strict=True)
        ]
        for pose, p in zip(self.pose, pair, strict=True):
            if "camera_x" in p:
                joints = p["data"]["joints"]
                knee = joints[[25, 26], 1].mean()
                ankle = joints[[27, 28], 1].mean()
                pose[:, 0] += p["camera_x"] * (
                    1 - ease((pose[:, 1] - knee) / (ankle - knee))
                )
        self.fall = ease((grid[:, 1] - center[: len(FACE), 1].max()) / 110)
        self.face_y = center[: len(FACE), 1].mean()
        # A stronger edge disagreement is usually a disocclusion. Switch
        # ownership there over a shorter interval than a broad luminance shift.
        ax, bx = [
            sample(p["data"]["image"], uv).astype(np.float32)
            for p, uv in zip(pair, coords, strict=True)
        ]
        self.disagree = ease(
            (cv2.GaussianBlur(np.mean(abs(ax - bx), axis=2), (5, 5), 0.9) - 4) / 18
        )

    @staticmethod
    def triangles(ny, nx):
        indices = np.arange(ny * nx, dtype=np.int32).reshape(ny, nx)
        a, b, c, d = (
            indices[:-1, :-1],
            indices[:-1, 1:],
            indices[1:, :-1],
            indices[1:, 1:],
        )
        return np.ascontiguousarray(
            np.vstack(
                [
                    np.column_stack([a.flat, c.flat, b.flat]),
                    np.column_stack([b.flat, c.flat, d.flat]),
                ]
            ),
            np.int32,
        )

    def raster(self, dest, uv):
        values = np.ascontiguousarray(
            np.column_stack((dest, np.ones(len(dest)), uv, np.ones(len(dest)))),
            np.float32,
        )
        out = GRID.copy()
        z = np.full((H, W), -1e20, np.float32)
        self.rig.mapper(
            W,
            H,
            values.ctypes.data,
            self.tri.ctypes.data,
            len(self.tri),
            z.ctypes.data,
            out.ctypes.data,
        )
        return out

    def render(self, c, q, delay, aperture, roundness, blink):
        f = np.clip(q + delay * np.sin(q * np.pi) * self.fall, 0, 1)[:, None]
        dest = self.pose[0] * (1 - f) + self.pose[1] * f
        # Preserve a small asymmetrical weight transfer separately from the
        # photographed forward hinge. Feet remain registered to the floor.
        weight = 1 - ease((dest[:, 1] - self.face_y) / 350)
        dest[:, 0] += weight * (c["pelvis_x"] * 0.45 + c["head_yaw"] * 0.21)
        pixels = []
        boundaries = []
        for p, src in zip(self.pair, self.src, strict=True):
            uv = self.raster(dest, src)
            tex = p["expr"].render(
                aperture, roundness, blink, c["gaze_x"], c["gaze_y"], c.get("smile", 0)
            )
            color = p["photo"].sample(uv, tex)
            mat = sample(p["photo"].alpha, uv)[..., None]
            pixels.append(color * mat + self.rig.bg * (1 - mat))
            if "distance" in p:
                boundaries.append((mat, sample(p["distance"], uv)[..., None], color))
        ca, cb = pixels
        chart = self.raster(dest, self.g.reshape(-1, 2))
        unreliable = sample(self.disagree, chart)
        mix = q + (ease((q - 0.27) / 0.46) - q) * unreliable
        ans = ca + (cb - ca) * mix[..., None]
        if boundaries:
            # A fitted foreground contour is one surface. Between sparse photos
            # two disagreeing soft mattes must not uncover a second, grey scalp.
            m0, d0, p0 = boundaries[0]
            m1, d1, p1 = boundaries[1]
            edge = ease(np.abs(m0 - m1) / 0.42)
            coverage = ease((d0 * (1 - q) + d1 * q + 0.78) / 1.56)
            a0 = m0 * (1 - mix[..., None])
            a1 = m1 * mix[..., None]
            surface = (p0 * a0 + p1 * a1) / np.maximum(a0 + a1, 0.00001)
            single = surface * coverage + self.rig.bg * (1 - coverage)
            ans += (single - ans) * edge
        ans += (self.rig.image - ans) * self.floor
        return np.uint8(np.clip(np.rint(ans), 0, 255))


class BowBust:
    def __init__(self, work, actor, rig, head):
        with Path(__file__).with_name("bow-material.csv").open() as stream:
            manual = [r for r in csv.DictReader(stream) if r["actor"] == actor]
        if not manual:
            raise ValueError(f"Missing garment correspondences for {actor}")
        self.plates = []
        names = ["body-front", "mid-bow", "mid-high-bow"]
        if actor == "jihu":
            names[2:2] = ["medium-bow", "medium-high-bow"]
        for name in names:
            k = next(i for i, (n, _) in enumerate(head.items) if n == name)
            h = head.items[k][1]
            with np.load(work / "registration" / actor / (name + ".npz")) as z:
                data = dict(z)
            photo = (
                rig.photograph
                if not self.plates
                else Photograph(work, actor, name, data)
            )
            self.plates.append(
                {"head": h, "data": data, "photo": photo, "expr": head.expressions[k]}
            )
        first, last = self.plates[0], self.plates[-1]
        ears = np.array([p["head"]["ear"][1] for p in self.plates])
        self.stops = (ears - ears[0]) / (ears[-1] - ears[0])
        if len(self.plates) == 3:
            self.stops[1] = np.clip(self.stops[1], 0.25, 0.72)
        self.stops = [float(s) for s in self.stops]
        if np.any(np.diff(self.stops) <= 0):
            raise ValueError(f"{actor}: bow plates must descend in camera order")
        hips = [p["data"]["joints"][[23, 24], 0].mean() for p in self.plates]
        for i, (p, at) in enumerate(zip(self.plates, self.stops, strict=True)):
            endpoints = ("neutral", "bent")
            if i in (0, len(self.plates) - 1):
                end = endpoints[int(i != 0)]
                p["fabric"] = np.float32(
                    [[r[end + "_x"], r[end + "_y"]] for r in manual]
                )
            else:
                p["fabric"] = correspond_materials(first, last, p, at, manual)[1]
            p["marks"] = outline(p)
            if actor == "jihu":
                p["camera_x"] = hips[0] * (1 - at) + hips[-1] * at - hips[i]
                mask = (p["photo"].alpha >= 0.50).astype(np.uint8)
                p["distance"] = cv2.distanceTransform(
                    mask, cv2.DIST_L2, 5
                ) - cv2.distanceTransform(1 - mask, cv2.DIST_L2, 5)
        self.segments = [
            Segment(rig, pair, first) for pair in itertools.pairwise(self.plates)
        ]
        peak = controls(actor, "bow", CAST[actor].bottom + 0.08, 2.78)
        self.max_head = peak["head_pitch"]
        self.max_body = peak["body_pitch"]

    def stage(self, c):
        stage = np.clip(c["head_pitch"] / self.max_head, 0, 1)
        body = np.clip(c["body_pitch"] / self.max_body, 0, 1)
        i = int(
            np.clip(
                np.searchsorted(self.stops, stage, side="left") - 1,
                0,
                len(self.segments) - 1,
            )
        )
        lo, hi = self.stops[i : i + 2]
        return (
            i,
            float((stage - lo) / (hi - lo)),
            float(np.clip((body - stage) / (hi - lo), -0.16, 0.16)),
        )

    def pose_face(self, c):
        i, f, _ = self.stage(c)
        a, b = self.plates[i : i + 2]
        out = a["head"]["face"][:468] * (1 - f) + b["head"]["face"][:468] * f
        out[:, 0] += c["pelvis_x"] * 0.45 + c["head_yaw"] * 0.21
        if "camera_x" in a:
            out[:, 0] += a["camera_x"] * (1 - f) + b["camera_x"] * f
        return out

    def render(self, c, aperture, roundness, blink):
        i, q, delay = self.stage(c)
        return self.segments[i].render(c, q, delay, aperture, roundness, blink)
