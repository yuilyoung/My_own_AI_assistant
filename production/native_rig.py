"""Project a photographic surface through articulated, constant-length joint transforms."""

import ctypes
import subprocess
from pathlib import Path

import cv2
import numpy as np
from photo_sampling import Photograph
from scipy.interpolate import LinearNDInterpolator

W, H = 384, 640
F = 1750.0
CAM = np.float32([192.0, 310.0])
cv2.setNumThreads(1)


def ease(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def rot(pitch=0.0, yaw=0.0, roll=0.0):
    # Camera space is +Y down and +Z toward the viewer. In a forward
    # bow the top of the ribcage travels toward the lens, while the nose
    # descends relative to the ears.
    p, y, r = np.radians([pitch, yaw, roll])
    cp, cy, cr = np.cos([p, y, r])
    sp, sy, sr = np.sin([p, y, r])
    return (
        np.float32([[cr, -sr, 0], [sr, cr, 0], [0, 0, 1]])
        @ np.float32([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
        @ np.float32([[1, 0, 0], [0, cp, sp], [0, -sp, cp]])
    )


def local(points, pivot, rotation, newpivot):
    return (points - pivot) @ rotation.T + newpivot


def line_weight(points, a, b, radius):
    v = b - a
    t = np.clip(((points - a) @ v) / max(1, v @ v), 0, 1)
    d = np.linalg.norm((points - a) - v * t[:, None], axis=1)
    return 1.0 - ease((d - radius * 0.68) / max(3, radius * 0.6)), t


def rasterizer(build):
    src = Path(__file__).with_name("photo_surface.cpp")
    build.mkdir(parents=True, exist_ok=True)
    binary = build / "photo_surface.so"
    if not binary.exists() or binary.stat().st_mtime < src.stat().st_mtime:
        subprocess.run(
            [
                "c++",
                "-std=c++17",
                "-O3",
                "-fPIC",
                "-shared",
                str(src),
                "-o",
                str(binary),
            ],
            check=True,
        )
    lib = ctypes.CDLL(str(binary)).texture_map
    lib.argtypes = [
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.c_void_p,
    ]
    lib.restype = None
    return lib


class PhotoRig:
    def __init__(self, work, actor):
        self.data = dict(np.load(work / "registration" / actor / "body-front.npz"))
        self.image = self.data["image"]
        self.photograph = Photograph(work, actor, "body-front", self.data)
        self.bg = self.data["background"]
        self.face = self.data["face"]
        self.pose = self.data["joints"]
        self.actor = actor
        self.mapper = rasterizer(work / "build")
        self.alpha = np.clip(
            (self.data["alpha"].astype("float32") / 255 - 0.035) / 0.91, 0, 1
        )
        ys, _xs = np.where(self.alpha > 0.15)
        self.top = float(ys.min())
        self.face_center = self.face[[234, 454]].mean(0)
        self.chin = self.face[152]
        self.jaw_width = float(np.linalg.norm(self.face[234] - self.face[454]))
        self.crown_x = float(self.face[10, 0])
        self.crown_y = float(self.top)
        self.hip2 = self.pose[[23, 24]].mean(0)
        self.should2 = self.pose[[11, 12]].mean(0)
        self.knee = self.pose[[25, 26], 1].mean()
        self.ankle = self.pose[[27, 28], 1].mean()
        self.mass_scale = np.linalg.norm(self.pose[11] - self.pose[12]) / 108.0
        # Mouth/eyelids inherit the measured 3D facial surface including protruding
        # lips, cheekbones and brow. Use the ears as the depth reference plane.
        self.face_depth = (
            self.data["face_depth"] - self.data["face_depth"][[234, 454]].mean()
        )
        self.face_interpolator = LinearNDInterpolator(
            self.face, self.face_depth, fill_value=np.nan
        )
        self.hip = np.float32([*self.hip2, 0])
        self.should = np.float32([*self.should2, 0])
        ear = self.face[[234, 454]].mean(0)
        self.skull = np.r_[
            CAM + (ear - CAM) * (1 - 40 * self.mass_scale / F), 40 * self.mass_scale
        ].astype("float32")
        nxy = self.should2 - [0, 12 * self.mass_scale]
        self.neck = np.r_[
            CAM + (nxy - CAM) * (1 + 2 * self.mass_scale / F), -2 * self.mass_scale
        ].astype("float32")
        self.head_radius_x = self.jaw_width * 0.70
        self.head_radius_y = (self.chin[1] - self.crown_y) * 0.54
        self.head_center = np.float32([self.crown_x, self.crown_y + self.head_radius_y])
        self.cloth_region = None
        if self.actor in ("hana", "seorin"):
            # Learn this particular skirt's fabric colour from the hip panel and
            # trace the connected component. A dark sleeve can occupy the same
            # rows as the skirt without inheriting any of its dynamics.
            col = self.image.astype(np.float32)
            hx, hy = self.hip2.astype(int)
            ref = np.median(col[hy - 5 : hy + 6, hx - 4 : hx + 5], axis=(0, 1))
            avg = col.mean(2)
            normal = col / np.maximum(col.sum(2, keepdims=True), 1.0)
            chrom = np.max(abs(normal - ref / ref.sum()), axis=2)
            yy, _xx = np.mgrid[:H, :W]
            cloth = (
                (chrom < 0.098)
                & (avg < ref.mean() * 1.75 + 12)
                & (self.alpha > 0.13)
                & (yy > hy - 95)
                & (yy < self.ankle - 28)
            )
            _, labels = cv2.connectedComponents(cloth.astype(np.uint8))
            panel = (labels == labels[hy, hx]) & (labels != 0)
            if not panel.any():
                raise ValueError(f"{self.actor}: skirt panel not identified at hips")
            panel = cv2.morphologyEx(
                panel.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)
            )
            cnt, _ = cv2.findContours(panel, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            cv2.drawContours(panel, [max(cnt, key=cv2.contourArea)], -1, 1, -1)
            rows = np.flatnonzero(np.any(panel[:, hx - 8 : hx + 9] > 0, axis=1))
            self.waist = float(rows[0])
            self.hem = float(rows[-1])
            self.cloth_region = cv2.GaussianBlur(
                cv2.dilate(panel, np.ones((3, 3), np.uint8)).astype(np.float32),
                (3, 3),
                0.6,
            )
        # Dense source pixels are transported once through the spatial surface.
        # Cull vertices outside the matte, except a narrow antialiased border.
        step = 3
        gv, gu = np.mgrid[0:H:step, 0:W:step]
        points = np.column_stack([gu.ravel(), gv.ravel()]).astype("float32")
        hh, ww = gu.shape
        cells = np.arange(hh * ww).reshape(hh, ww)[:-1, :-1].ravel()
        tri = np.vstack(
            [
                np.column_stack([cells, cells + 1, cells + ww]),
                np.column_stack([cells + 1, cells + ww + 1, cells + ww]),
            ]
        )
        mask = cv2.dilate(
            (self.alpha > 0.03).astype("uint8"), np.ones((9, 9), np.uint8)
        )
        keep = np.any(
            mask[points[tri, 1].astype(int), points[tri, 0].astype(int)] > 0, axis=1
        )
        used, ids = np.unique(tri[keep], return_inverse=True)
        self.tri = ids.reshape(-1, 3).astype("int32")
        self.xy = points[used]
        self.base = self.geometry(self.xy)
        self.facial = self.geometry(self.face)
        self.base["head"] = self.base["head"].astype("float32")
        self.uv0 = self.xy.copy()
        self.render_uv = self.uv0.copy()
        self.texture = self.image.copy()
        self.texture_alpha = self.alpha.copy()
        self.base_floor = float(self.ankle - 8)

    def geometry(self, xy):
        x, y = xy.T
        j = self.pose
        mass = self.mass_scale
        sh = self.should2
        hip = self.hip2
        face = self.face
        # Volumetric cross sections provide camera-facing depth; neutral projection
        # is calibrated pixel-for-pixel before the joint transforms are applied.
        body_width = np.interp(
            y,
            [sh[1], hip[1] - 55, hip[1] + 24, self.knee, self.ankle],
            [
                abs(j[11, 0] - j[12, 0]) * 0.56,
                abs(j[11, 0] - j[12, 0]) * 0.38,
                abs(j[23, 0] - j[24, 0]) * 0.85,
                49 * mass,
                36 * mass,
            ],
        )
        depth = (
            np.sqrt(np.maximum(0, 1 - ((x - hip[0]) / np.maximum(12, body_width)) ** 2))
            * 28
            * mass
        )
        headmask = ease((self.chin[1] + 10 * mass - y) / (14 * mass))
        headspan = np.clip(
            1.0
            - np.maximum(0, np.abs(x - self.face_center[0]) - self.head_radius_x + 5)
            / 12,
            0,
            1,
        )
        headmask *= headspan
        # Keep the jaw rigid down to the actual chin. Its separate depth supplies
        # correct overlap with collar and neck, especially in the lowest bow.
        headheight = (y - self.head_center[1]) / self.head_radius_y
        headwidth = (x - self.head_center[0]) / self.head_radius_x
        zhead = 29 * mass * np.sqrt(np.maximum(0.015, 1 - headheight**2 - headwidth**2))
        zhead += self.skull[2] if getattr(self, "calibrated_head", False) else 0.0
        zface = self.face_interpolator(xy)
        inside = np.isfinite(zface)
        zhead = np.where(inside, zface, zhead)
        headmask = np.where(inside, 1.0, headmask)
        neckmask = (
            (
                1.0
                - ease(
                    (y - self.chin[1] + 1) / (max(10, self.neck[1] - self.chin[1]) + 6)
                )
            )
            * (1 - headmask)
            * ease(1.0 - np.abs(x - self.skull[0]) / max(12.0, 0.3 * self.jaw_width))
        )
        neckdepth = (
            15
            * mass
            * np.sqrt(np.clip(1 - ((x - self.skull[0]) / (14 * mass)) ** 2, 0, 1))
        )
        depth = (
            depth * (1 - headmask - neckmask) + zhead * headmask + neckdepth * neckmask
        )
        torso = ease((self.knee - y) / (self.knee - hip[1] + 6))
        torso = np.where(y <= hip[1] + 5, 1.0, torso)
        armweights = []
        foreweights = []
        bowarms = []
        bowfore = []
        fore_base = []
        for side in (0, 1):
            shoulder, elbow, wrist = j[[11 + side, 13 + side, 15 + side]]
            tip = j[[17 + side, 19 + side, 21 + side]].mean(0)
            extend = wrist + (tip - wrist) * 1.50
            u, _ = line_weight(xy, shoulder, elbow, 20 * mass)
            v, vt = line_weight(xy, elbow, wrist, 17 * mass)
            h, _ = line_weight(xy, wrist, extend, 14 * mass)
            mask = (
                np.maximum.reduce([u, v, h])
                * ease((y - shoulder[1] + 6) / 18)
                * (1.0 - headmask)
            )
            armweights.append(mask)
            foreweights.append(np.maximum(v * ease((vt + 0.17) / 0.55), h))
            fore_base.append((shoulder, elbow, wrist))
            # A photographed sleeve is a continuous skinning region. Cylindrical
            # distance from a bone alone would pull the cuff middle but leave a
            # wider side on the counterrotating torso. Locate the visible sleeve
            # boundary on each scanline and carry that complete fabric region.
            side_sign = np.sign(shoulder[0] - self.face_center[0])
            rows = np.arange(H)
            anchor_x = np.interp(
                rows,
                [shoulder[1], elbow[1], wrist[1], extend[1]],
                [shoulder[0], elbow[0], wrist[0], extend[0]],
            )
            max_y = max(extend[1], wrist[1] + mass * 19)
            inner = anchor_x - side_sign * 18 * mass
            for row in range(max(0, int(shoulder[1] - 6)), min(H - 1, int(max_y + 4))):
                in_row = np.flatnonzero(self.alpha[row] > 0.42)
                runs = np.split(in_row, np.flatnonzero(np.diff(in_row) > 1) + 1)
                separate = [
                    v
                    for v in runs
                    if len(v) > 1
                    and (v.mean() - self.hip2[0]) * side_sign
                    > abs(shoulder[0] - self.hip2[0]) * 0.51
                    and np.min(np.abs(v - anchor_x[row])) < 19 * mass
                ]
                if separate:
                    comp = min(
                        separate, key=lambda v: np.min(np.abs(v - anchor_x[row]))
                    )
                    if len(comp) < 55 * mass:
                        inner[row] = comp.min() - 4 if side_sign > 0 else comp.max() + 4
            inner = cv2.GaussianBlur(
                inner.astype(np.float32)[:, None], (1, 9), 1.4
            ).ravel()
            lateral = (x - inner[np.clip(y.astype(int), 0, H - 1)]) * side_sign
            full = (
                ease((lateral + 1) / 7)
                * ease((y - shoulder[1] + 9) / 21)
                * ease((max_y + 6 - y) / 8)
                * (1.0 - headmask)
            )
            bowarms.append(np.maximum(mask, full))
            bowfore.append(ease((y - elbow[1] + 11 * mass) / (22 * mass)))
        # All arm bones follow the torso translation as a chain. Camera-depth
        # weighting is kept separate from any image-domain blending.
        for a in armweights:
            depth = depth * (1 - a) + 15 * mass * a
        xyworld = CAM + (xy - CAM) * (1 - depth[:, None] / F)
        world = np.column_stack([xyworld, depth]).astype("float32")
        skirt = np.zeros(len(xy), np.float32)
        hemprogress = skirt.copy()
        if self.actor in ("hana", "seorin"):
            # Segment the photographed skirt itself, independent of both legs.
            # A row's offset is uniform across its pleats; the hem follows a
            # delayed pelvis translation while each shoe remains on its mark.
            yi = np.clip(y.astype(int), 0, H - 1)
            xi = np.clip(x.astype(int), 0, W - 1)
            skirt = self.cloth_region[yi, xi] * (
                1.0 - np.maximum(bowarms[0], bowarms[1])
            )
            hemprogress = np.clip(
                (y - self.waist) / (self.hem - self.waist), 0, 1
            ).astype("float32")
        jaw = np.zeros(len(xy), np.float32)
        if getattr(self, "calibrated_head", False):
            height = max(2.0, self.chin[1] - face[13, 1])
            jaw = (
                ease((y - face[13, 1]) / (height * 0.84))
                * ease((self.chin[1] + 1 - y) / 4)
                * inside.astype(float)
            )
        return {
            "jaw": jaw,
            "skirt": skirt,
            "hemprogress": hemprogress,
            "world": world,
            "head": headmask.astype("float32"),
            "neck": neckmask.astype("float32"),
            "body": torso.astype("float32"),
            "arms": np.array(armweights, dtype="float32"),
            "fore": np.array(foreweights, dtype="float32"),
            "bowarms": np.asarray(bowarms, np.float32),
            "bowfore": np.asarray(bowfore, np.float32),
            "bones": fore_base,
            # Sleeve caps and outer collar respond together to the clavicle.
            "clavicle": np.asarray(
                [
                    ease((x - sh[0]) / (j[11 + side, 0] - sh[0]))
                    * (1.0 - ease(np.abs(y - sh[1]) / (46 * mass)))
                    * (1.0 - headmask)
                    for side in (0, 1)
                ],
                np.float32,
            ),
        }

    def pose_points(self, surf, c):
        pts = surf["world"]
        body = rot(c["body_pitch"], c["body_yaw"], c["body_roll"])
        neck = rot(c["neck_pitch"], c["neck_yaw"], c["neck_roll"])
        head = rot(c["head_pitch"], c["head_yaw"], c["head_roll"])
        pelvis = self.hip + np.float32([c["pelvis_x"], c["pelvis_y"], c["pelvis_z"]])
        bodypos = local(pts, self.hip, body, pelvis)
        neck0 = local(self.neck, self.hip, body, pelvis)
        skull1 = local(self.skull, self.neck, neck, neck0)
        neckpos = local(pts, self.neck, neck, neck0)
        headpos = local(pts, self.skull, head, skull1)
        out = pts + (bodypos - pts) * surf["body"][:, None]
        for side, (shoulder, elbow, wrist) in enumerate(surf["bones"]):
            sh = np.float32([*shoulder, 0])
            el = np.float32([*elbow, 0])
            pivot = local(sh, self.hip, body, pelvis)
            if "clavicle" in c:
                sternum = local(self.neck, self.hip, body, pelvis)
                lifted = local(pivot, sternum, rot(roll=c["clavicle"][side]), sternum)
                out += (lifted - pivot) * surf["clavicle"][side, :, None]
                pivot = lifted
            ar = rot(c["arm_pitch"][side], c["arm_yaw"][side], c["arm_roll"][side])
            fore = rot(c["fore_pitch"][side], c["fore_yaw"][side], c["fore_roll"][side])
            end = local(el, sh, ar, pivot)
            arm = local(pts, sh, ar, pivot)
            lower = local(pts, el, fore, end)
            stage = c.get("follow_sleeve", 0.0)
            fw = surf["fore"][side]
            aw = surf["arms"][side]
            if stage > 0:
                fw = fw + (surf["bowfore"][side] - fw) * stage
                aw = aw + (surf["bowarms"][side] - aw) * stage
            arm += (lower - arm) * fw[:, None]
            out += (arm - out) * aw[:, None]
        if self.actor in ("hana", "seorin"):
            h = surf["hemprogress"][:, None]
            base = local(
                pts,
                self.hip,
                rot(0, c["body_yaw"] * 0.6, c["body_roll"] * 0.24),
                pelvis,
            )
            # Waist follows the hinge; skirt falls under gravity with a small delayed swing.
            free = pts + np.float32(
                [c["cloth_dx"], c["pelvis_y"] * 0.45, c["pelvis_z"] * 0.45]
            )
            cloth = base * (1 - h) + free * h
            out += (cloth - out) * surf["skirt"][:, None]
        out += (neckpos - out) * surf["neck"][:, None]
        out += (headpos - out) * surf["head"][:, None]
        if c.get("jaw_open", 0.0) > 0.015:
            jaw = surf["jaw"] * c["jaw_open"] * self.mass_scale
            out[:, 1] += jaw * 1.55
            out[:, 2] -= jaw * 0.60
        inv = F / (F - out[:, 2])
        screen = CAM + (out[:, :2] - CAM) * inv[:, None]
        return screen.astype("float32"), out[:, 2], inv

    def texture_coordinates(self, c):
        screen, z, inv = self.pose_points(self.base, c)
        return self.uv_map(screen, z, inv)

    def uv_map(self, screen, z, inv):
        mesh = np.ascontiguousarray(
            np.column_stack([screen, z, self.uv0, inv]), dtype="float32"
        )
        uv = np.full((H, W, 2), -1000, np.float32)
        depth = np.full((H, W), -1e20, np.float32)
        self.mapper(
            W,
            H,
            mesh.ctypes.data,
            self.tri.ctypes.data,
            len(self.tri),
            depth.ctypes.data,
            uv.ctypes.data,
        )
        return uv

    def register_hanging_fingertips(self, peak):
        # MediaPipe Pose tracks the index, pinkie and thumb, but a hand can extend
        # below their estimated endpoints. Identify any orphaned portion of the
        # original photographed hand at maximum foreshortening, and bind it to
        # the same forearm as the wrist for every frame of the performance.
        uv = self.texture_coordinates(peak)
        alpha = cv2.remap(self.alpha, uv, None, cv2.INTER_LINEAR)
        n, labels, stats, _ = cv2.connectedComponentsWithStats(
            (alpha > 0.30).astype(np.uint8)
        )
        x, y = self.xy.T
        for k in range(1, n):
            if not 4 <= stats[k, cv2.CC_STAT_AREA] <= 220:
                continue
            source = uv[labels == k]
            center = np.median(source, axis=0)
            for side in (0, 1):
                wrist = self.pose[15 + side]
                if (
                    abs(center[0] - wrist[0]) > 32 * self.mass_scale
                    or not wrist[1] + 10 < center[1] < wrist[1] + 73 * self.mass_scale
                ):
                    continue
                end = float(source[:, 1].max()) + 12
                anchor_x = wrist[0] + np.clip(
                    (y - wrist[1]) / max(12.0, center[1] - wrist[1]), 0, 1
                ) * (center[0] - wrist[0])
                fingers = (
                    (
                        1.0
                        - ease(
                            (abs(x - anchor_x) - 13 * self.mass_scale)
                            / (9 * self.mass_scale)
                        )
                    )
                    * ease((y - wrist[1] + 6) / 12)
                    * ease((end + 8 - y) / 7)
                )
                self.base["bowarms"][side] = np.maximum(
                    self.base["bowarms"][side], fingers
                )
                self.base["bowfore"][side] = np.maximum(
                    self.base["bowfore"][side], fingers
                )

    def render(self, c, tex, matte=None):
        uv = self.texture_coordinates(c)
        color = self.photograph.sample(uv, tex)
        amount = cv2.remap(
            self.alpha if matte is None else matte,
            uv,
            None,
            cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_CONSTANT,
        )[:, :, None]
        composite = color * amount + self.bg * (1 - amount)
        stage = c.get("follow_sleeve", 0.0)
        if self.cloth_region is not None and self.hem < self.knee and stage > 0:
            # A hanging hand can pass in front of a flared short skirt. A single
            # UV per pixel binds its outer hem to the fingers at that overlap.
            # Project the complete skirt behind the separately masked hand.
            pts = self.base["world"]
            offset = np.float32([c["pelvis_x"], c["pelvis_y"], c["pelvis_z"]])
            waist = local(
                pts,
                self.hip,
                rot(0, c["body_yaw"] * 0.6, c["body_roll"] * 0.24),
                self.hip + offset,
            )
            free = pts + np.float32([c["cloth_dx"], offset[1] * 0.45, offset[2] * 0.45])
            h = self.base["hemprogress"][:, None]
            cloth = waist * (1 - h) + free * h
            inv = F / (F - cloth[:, 2])
            garment_uv = self.uv_map(
                CAM + (cloth[:, :2] - CAM) * inv[:, None], cloth[:, 2], inv
            )
            fabric = self.photograph.sample(garment_uv, tex)
            fabric_alpha = cv2.remap(
                self.alpha * self.cloth_region, garment_uv, None, cv2.INTER_LINEAR
            )[:, :, None]
            other_alpha = cv2.remap(
                self.alpha * (1.0 - self.cloth_region), uv, None, cv2.INTER_LINEAR
            )[:, :, None]
            underneath = fabric * fabric_alpha + self.bg * (1.0 - fabric_alpha)
            with_hand = color * other_alpha + underneath * (1.0 - other_alpha)
            # Preserve the original tucked waistband. This transition is inside
            # a continuous, opaque panel, well above the passing fingertips.
            mix = stage * ease((np.arange(H) - self.waist - 14) / 36)[:, None, None]
            composite += (with_hand - composite) * mix
        return np.clip(np.rint(composite), 0, 255).astype("uint8")
