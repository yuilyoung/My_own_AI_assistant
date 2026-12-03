"""Register real bowed crown, eyelids and chin on a common anatomical head surface."""

import cv2
import numpy as np
from native_rig import CAM, F, H, W, ease, local, rot
from photo_expressions import ExpressionRig

# MediaPipe's published face outline; retain brows, lips and canthi inside it.
OVAL = [
    10,
    338,
    297,
    332,
    284,
    251,
    389,
    356,
    454,
    323,
    361,
    288,
    397,
    365,
    379,
    378,
    400,
    377,
    152,
    148,
    176,
    149,
    150,
    136,
    172,
    58,
    132,
    93,
    234,
    127,
    162,
    21,
    54,
    103,
    67,
    109,
]


def head_plate(data, actor):
    face = data["face"]
    j = data["joints"]
    im = data["image"]
    alpha = data["alpha"].astype(np.float32) / 255
    if not len(face):
        return None
    ear = face[[234, 454]].mean(0)
    chin = face[152]
    span = np.linalg.norm(face[33] - face[263])
    half = span * 1.09
    gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    yy, xx = np.mgrid[:H, :W]
    ymin = int(np.flatnonzero(np.any((alpha > 0.52) & (abs(xx - ear[0]) < half * 0.70), axis=1))[0])
    height = chin[1] + 2 - ymin
    # Segment hair against the actual clothing and studio. Below the temples the
    # facial oval is the hard inner boundary, avoiding bowed jacket/shoulder pixels.
    oval = np.zeros((H, W), np.uint8)
    cv2.fillPoly(oval, [np.rint(face[OVAL]).astype("int32")], 255)
    oval = cv2.dilate(oval, np.ones((3, 3), np.uint8))
    yc = ymin + height * 0.47
    xcenter = face[10, 0]
    ell = ((xx - xcenter) / (half * 1.10)) ** 2 + ((yy - yc) / (height * 0.54)) ** 2
    candidate = (ell < 1.04) & (alpha > 0.2) & (yy < chin[1] + 1)
    mask = np.zeros((H, W), np.uint8)
    mask[candidate] = cv2.GC_PR_BGD
    hair = (
        (gray < max(86, float(np.percentile(gray[oval > 0.5], 27))))
        & (ell < 0.95)
        & (yy < chin[1] - 3)
    )
    mask[((candidate & ((yy < ear[1] - 8) | hair)) | (oval > 0))] = cv2.GC_PR_FGD
    mask[(oval > 0) & (ell < 1.30)] = cv2.GC_FGD
    mask[(candidate & hair & (yy < face[10, 1]) & (abs(xx - xcenter) < half * 0.74))] = cv2.GC_FGD
    bound = cv2.boundingRect(np.uint8(ell < 1.49))
    x, y, w, h = bound
    lab = mask[y : y + h, x : x + w].copy()
    roi = im[y : y + h, x : x + w]
    cv2.setRNGSeed(33)
    cv2.grabCut(
        roi,
        lab,
        None,
        np.zeros((1, 65), np.float64),
        np.zeros((1, 65), np.float64),
        3,
        cv2.GC_INIT_WITH_MASK,
    )
    seg = np.zeros_like(alpha)
    seg[y : y + h, x : x + w] = np.isin(lab, [cv2.GC_FGD, cv2.GC_PR_FGD])
    seg *= alpha
    seg = np.maximum(seg, (oval > 0) * alpha)
    seg[yy > chin[1] + 2] = 0
    if actor in ("hana", "seorin"):
        # Long locks cross the cheek/chin line. Keep both complete contours,
        # including tips lying over the blouse, so cutting at ear height never
        # leaves a stationary dark strip when the skull rotates.
        B, G, R = cv2.split(im.astype(float))
        lateral = np.abs(xx - ear[0])
        sh = j[[11, 12]].mean(0)
        lower_bound = sh[1] + 92 if actor == "hana" else chin[1] + 20
        dark = (
            (gray < 100) & (R - G < 32) & (B < G + 23)
            if actor == "hana"
            else (gray < 102) & (G < R + 5) & (B < R + 13)
        )
        extra = (
            dark
            & (alpha > 0.14)
            & (yy >= ymin)
            & (yy <= lower_bound)
            & (lateral < span * (1.79 if actor == "hana" else 1.36))
        )
        extra &= (yy < chin[1] + 3) | (lateral > span * 0.5)
        if actor == "hana":
            extra &= (yy < chin[1] + 6) | (R - G < 18) | (B > G + 1)
        connected = ((seg > 0.3) | extra).astype("uint8")
        num, labels = cv2.connectedComponents(connected)
        which = np.unique(labels[(seg > 0.8) & (yy < ear[1])])
        in_head = np.isin(labels, which[which != 0])
        seg = np.maximum(seg, in_head * alpha)
    seg = cv2.GaussianBlur(seg.astype("float32"), (3, 3), 0.55)
    top = int(np.where(seg > 0.45)[0].min())
    return {
        "image": im,
        "pts": face[:468].copy(),
        "ear": ear,
        "face": face,
        "span": span,
        "top": top,
        "chin": chin,
    }


class RegisteredHead:
    def __init__(self, work, study, rig):
        self.rig = rig
        self.items = []
        self.work = work
        self.study = study
        for name in [
            "body-front",
            "mid-bow",
            "medium-bow",
            "medium-high-bow",
            "mid-high-bow",
            "bow",
        ]:
            path = work / "registration" / rig.actor / (name + ".npz")
            if not path.is_file():
                continue
            d = dict(np.load(path))
            occluded = False
            if not len(d["face"]) and rig.actor == "doyun" and name == "bow":
                # His lowered fringe covers both eyes. These five reference points
                # are measured directly in the 384x640 bowed plate: left/right
                # temples, nose tip, lip line, chin. No foreign face is substituted.
                from scipy.interpolate import RBFInterpolator

                raw = self.items[0][1]["face"]
                fr = raw[[234, 454]].mean(0)
                rel = raw - fr
                pred = np.column_stack(
                    [
                        200 + rel[:, 0] * 0.89,
                        188 + rel[:, 1] * 0.66 + np.clip(rig.face_depth, 0, 32) * 0.44,
                    ]
                )
                indices = [234, 454, 1, 13, 152]
                target = np.float32([[176, 188], [223, 188], [200, 202], [200, 209], [200, 214]])
                offset = RBFInterpolator(
                    pred[indices],
                    target - pred[indices],
                    kernel="thin_plate_spline",
                    smoothing=0.6,
                )(pred)
                d["face"] = (pred + offset).astype("float32")
                occluded = True
            plate = head_plate(d, rig.actor)
            if plate is not None:
                plate["occluded"] = occluded
            if plate is not None:
                self.items.append((name, plate))
        if len(self.items) < 2:
            raise ValueError(f"{rig.actor}: need original standing + a measured bowed head")
        self.neutral = self.items[0][1]
        ref = self.neutral
        span = ref["span"]
        self.plates = [q[1] for q in self.items]
        self.indices = [
            {
                "body-front": 0.0,
                "mid-bow": 0.38,
                "medium-bow": 0.51,
                "medium-high-bow": 0.65,
                "mid-high-bow": (
                    0.84 if rig.actor == "jihu" else 0.76 if rig.actor == "hyeonu" else 0.69
                ),
                "bow": 1.0,
            }[q[0]]
            for q in self.items
        ]
        self.max_angle = 52.0
        # Use the distance across eye corners as horizontal registration. Head width
        # cannot pulse as exposure changes or as the body hinges.
        self.local = []
        for p in self.plates:
            scale = span / p["span"]
            self.local.append((p["pts"] - p["ear"]) * scale)
        # Two registered photographic observations of each eye/nose/lip location
        # determine its rigid forward depth by weak-perspective stereo about the ears.
        a = np.radians(self.max_angle)
        neutral = self.local[0]
        deep = self.local[-1]
        self.z = np.clip((deep[:, 1] - np.cos(a) * neutral[:, 1]) / np.sin(a), -25, 32).astype(
            "float32"
        )
        self.n = 468
        # Real donor pixels for every expression. The cropped mouth/eyelids move
        # in unison with the projected skull, including during the bow.
        self.expressions = [
            ExpressionRig(study, rig.actor, p["image"], p["face"]) for p in self.plates
        ]

    def geometry(self, c):
        r = self.rig
        b = rot(c["body_pitch"], c["body_yaw"], c["body_roll"])
        n = rot(c["neck_pitch"], c["neck_yaw"], c["neck_roll"])
        h = rot(c["head_pitch"], c["head_yaw"], c["head_roll"])
        pel = r.hip + np.float32([c["pelvis_x"], c["pelvis_y"], c["pelvis_z"]])
        base = local(r.neck, r.hip, b, pel)
        skull = local(r.skull, r.neck, n, base)
        z0 = r.skull[2] + self.z
        world0 = np.column_stack([CAM + (self.neutral["pts"] - CAM) * (1 - z0[:, None] / F), z0])
        world = local(world0, r.skull, h, skull)
        inv = F / (F - world[:, 2])
        xy = CAM + (world[:, :2] - CAM) * inv[:, None]
        # Choose the registered neighbouring photographic views by skull pitch.
        t = float(np.clip(c["head_pitch"] / self.max_angle, 0, 1))
        lo = min(np.searchsorted(self.indices, t, side="right") - 1, len(self.plates) - 2)
        lo = max(0, lo)
        hi = lo + 1
        frac = np.clip((t - self.indices[lo]) / (self.indices[hi] - self.indices[lo]), 0, 1)
        proj = (1 - frac) * self.local[lo] + frac * self.local[hi]
        center = CAM + (skull[:2] - CAM) * F / (F - skull[2])
        angle = np.radians(c["head_roll"])
        roll = np.float32([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]])
        # Real photographs also contain the change in visible lid and underside
        # of the jaw. This residual is restricted to 2.5 px at the rigid surface.
        expected = center + (proj @ roll.T) * (F - r.skull[2]) / (F - skull[2])
        corr = np.clip(expected[: self.n] - xy[: self.n], -2.5, 2.5)
        xy[: self.n] += corr * float(ease(t))
        return xy.astype("float32"), lo, hi, float(frac)
