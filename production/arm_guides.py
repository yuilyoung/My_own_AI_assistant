"""Register the photographed sleeve and hand at each joint before neural interpolation."""

import argparse
import json
import math
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np
from anchors import register_to_floor
from author import H, W, blur_alpha, clean_back, read_plate

cv2.setNumThreads(1)
YY, XX = np.mgrid[:H, :W].astype("float32")
GRID = np.stack([XX, YY], axis=-1)


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def normalized(v):
    return v / max(float(np.linalg.norm(v)), 0.001)


def directed(start, end):
    v = end - start
    u = normalized(v)
    rel = GRID - start
    along = rel @ u
    reach = np.linalg.norm(v)
    d = np.linalg.norm(rel - np.clip(along, 0, reach)[..., None] * u, axis=-1)
    return along, d, reach


def source_arm(plate):
    js = plate["joints"]
    sh, el, wr = js[[12, 14, 16]]
    hand_marks = plate.get("active_hand")
    if hand_marks is not None:
        wr = hand_marks[0]
    span = np.linalg.norm(js[11] - sh)
    finger = (js[20] * 0.7 + js[18] * 0.3) - wr
    tip = wr + normalized(finger) * np.clip(
        np.linalg.norm(finger) * 2.08, span * 0.38, span * 0.58
    )
    if hand_marks is not None:
        tip = hand_marks[[8, 12, 16, 20]].mean(0)
    joints = np.float32([sh, el, wr, tip])
    # Each segmented source supplies an overlap around its hinges. A rotated joint
    # still has cloth behind it where its neighbour starts to turn out of view.
    geoms = [directed(a, b) for a, b in zip(joints[:-1], joints[1:])]
    q0, d0, _ = geoms[0]
    q1, d1, l1 = geoms[1]
    q2, d2, _ = geoms[2]
    torso_edge = (
        sh[0]
        - span * 0.07
        + (js[24, 0] - sh[0] - span * 0.20)
        * np.clip((YY - sh[1]) / (js[24, 1] - sh[1]), 0, 1)
    )
    left = smooth((torso_edge + 5 - XX) / 6)
    # Preserve the sleeve cap a short way inside the shoulder joint.
    cap = np.exp(-(((YY - sh[1]) / (span * 0.21)) ** 2)) * 10
    up = smooth((torso_edge + cap + 5 - XX) / 6) * smooth((span * 0.24 - d0) / 4)
    fore = smooth((span * 0.22 - d1) / 3) * left
    hand = smooth((span * 0.245 - d2) / 3) * left
    # When the hand is folded back beside the biceps, visible fingers belong to
    # the distal segment and cannot be projected into the rotating upper sleeve.
    chroma = cv2.cvtColor(plate["image"], cv2.COLOR_BGR2YCrCb).astype(float)
    skin_weight = smooth((chroma[:, :, 1] - 127) / 10) * smooth(
        (chroma[:, :, 1] - chroma[:, :, 2] - 4) / 14
    )
    skin = skin_weight > 0.22
    hand_skin = skin & (q2 > -span * 0.105) & (d2 < span * 0.235)
    fore *= 1 - smooth((q1 - l1 - span * 0.015) / (span * 0.12)) * hand_skin
    up *= 1 - hand_skin
    hand *= skin_weight
    fore *= 1 - (
        skin_weight * smooth((q2 + span * 0.035) / (span * 0.1)) * (d2 < span * 0.24)
    )
    # Constrain non-overlapping regions to their nearest skeletal section.
    up *= 1 - smooth((q1 - span * 0.065) / (span * 0.09)) * smooth((d0 - d1 + 2) / 5)
    fore *= 1 - smooth(
        (np.linalg.norm(GRID - el, axis=-1) - span * 0.09) / (span * 0.09)
    ) * smooth((d1 - d0 + 3) / 6)
    hand *= smooth((q2 + span * 0.13) / (span * 0.12))
    fore *= 1 - smooth((q2 - span * 0.065) / (span * 0.07)) * smooth((d1 - d2 + 1) / 4)
    # Matte from the posed photo supplies the detailed sleeve, cuff and fingers.
    if hand_marks is not None:
        hull = np.zeros((H, W), np.uint8)
        cv2.fillConvexPoly(
            hull, cv2.convexHull(np.rint(hand_marks).astype(np.int32)), 255
        )
        hull = (
            cv2.GaussianBlur(
                cv2.dilate(hull, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))),
                (3, 3),
                0.55,
            )
            / 255.0
        )
        # The body detector's wrist can be a centimetre inside the palm in a
        # foreshortened wave. Use the dedicated 21-point hand tracking instead.
        distal = skin_weight * hull
        fore *= 1 - distal
        up *= 1 - distal
        hand = distal
        fore *= 1 - smooth((q1 - l1 - 1.5) / 5.5)
    alpha = blur_alpha(plate["alpha"])
    masks = [m.astype(np.float32) * alpha for m in (up, fore, hand)]
    return joints, masks


def rotated_bone(a, b, t):
    aa = math.atan2(a[1], a[0])
    bb = math.atan2(b[1], b[0])
    delta = (bb - aa + math.pi) % (2 * math.pi) - math.pi
    ang = aa + t * delta
    return np.float32([math.cos(ang), math.sin(ang)]) * (
        (1 - t) * np.linalg.norm(a) + t * np.linalg.norm(b)
    )


def interpolate_bones(a, b, t):
    out = [a[0] * (1 - t) + b[0] * t]
    for i in range(3):
        out.append(out[-1] + rotated_bone(a[i + 1] - a[i], b[i + 1] - b[i], t))
    return np.array(out, np.float32)


def matrix(a, b, c, d):
    u = normalized(b - a)
    v = normalized(d - c)
    source = np.column_stack([u, [-u[1], u[0]]])
    target = np.column_stack([v, [-v[1], v[0]]])
    m = (
        target
        @ np.diag([np.linalg.norm(d - c) / np.linalg.norm(b - a), 1.0])
        @ source.T
    )
    return np.column_stack([m, c - m @ a]).astype("float32")


class Frame:
    def __init__(self, img, joints, masks, background):
        self.image = img
        self.joints = joints
        self.masks = masks
        cover = np.maximum.reduce(masks)
        # Remove the old arm wherever it previously occluded the fixed backdrop;
        # objects outside its measured matte (trunk, clothing, feet) stay intact.
        old = smooth((cv2.dilate(cover, np.ones((5, 5), np.uint8)) - 0.045) / 0.38)[
            ..., None
        ]
        self.rest = (img * (1 - old) + background * old).astype(np.float32)
        # Reconstruct the narrow strip of shirt hidden behind the sleeve cap by
        # extending the adjacent torso texture. A grey studio-colour slit along
        # the shoulder is otherwise visible as soon as the upper arm turns.
        sh, el = joints[:2]
        length = np.linalg.norm(el - sh)
        for row in range(
            max(0, int(sh[1] - 0.24 * length)), min(H, int(el[1] + 0.32 * length))
        ):
            candidates = np.flatnonzero(masks[0][row] > 0.28)
            if not len(candidates):
                continue
            edge = int(candidates[-1])
            start = max(0, edge - round(0.22 * length))
            stop = min(W, edge + 5)
            near = np.arange(start, stop)
            donor = np.minimum(W - 1, edge + 8 + np.maximum(0, (edge - near) // 4))
            interior = np.linalg.norm(
                img[row, donor].astype(float) - background[row, donor].astype(float),
                axis=1,
            )
            a = (
                smooth((near - start) / 8)
                * smooth((el[1] + 0.3 * length - row) / (0.4 * length))
                * smooth((interior - 3) / 8)
            )
            inside = np.linalg.norm(
                img[row, near].astype(float) - background[row, near].astype(float),
                axis=1,
            )
            a = (a * smooth((inside - 3) / 11))[:, None]
            self.rest[row, near] = self.rest[row, near] * (1 - a) + img[row, donor] * a
        self.colours = [img.astype(np.float32) * mask[..., None] for mask in masks]

    def warp(self, dest):
        result = self.rest.copy()
        for k in range(3):
            m = matrix(*self.joints[k : k + 2], *dest[k : k + 2])
            mask = cv2.warpAffine(self.masks[k], m, (W, H), flags=cv2.INTER_LINEAR)[
                ..., None
            ]
            colour = cv2.warpAffine(self.colours[k], m, (W, H), flags=cv2.INTER_LINEAR)
            result = result * (1 - mask) + colour
        return np.uint8(np.clip(np.rint(result), 0, 255))


def aligned_frame(base, plate, neutral=False):
    joints, masks = source_arm(plate)
    if neutral:
        return Frame(base["image"], joints, masks, clean_back(base))
    im = register_to_floor(base, plate)
    q, p = base["joints"], plate["joints"]
    hip = q[[23, 24]].mean(0)
    hip0 = p[[23, 24]].mean(0)
    scale = np.clip(
        (q[[27, 28], 1].mean() - hip[1]) / (p[[27, 28], 1].mean() - hip0[1]), 0.82, 1.36
    )
    m = np.float32(
        [[scale, 0, hip[0] - scale * hip0[0]], [0, scale, hip[1] - scale * hip0[1]]]
    )
    mm = [cv2.warpAffine(v, m, (W, H), flags=cv2.INTER_LINEAR) for v in masks]
    return Frame(im, hip + (joints - hip0) * scale, mm, clean_back(base))


def infer(rife, model, a, b, t, tmp):
    f0, f1, out = [str(tmp / (v + ".png")) for v in ["a", "b", "out"]]
    cv2.imwrite(f0, a)
    cv2.imwrite(f1, b)
    subprocess.run(
        [
            str(rife),
            "-0",
            f0,
            "-1",
            f1,
            "-o",
            out,
            "-s",
            str(t),
            "-m",
            str(model),
            "-g",
            "-1",
            "-j",
            "1:1:1",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return cv2.imread(out)


def read_arm_plate(folder, name, action):
    plate = read_plate(folder, name)
    path = folder / "wave-hand.json"
    if action == "wave" and path.exists():
        data = json.loads(path.read_text())
        if name in data:
            plate["active_hand"] = np.asarray(data[name], np.float32)
    return plate


def author(args):
    reg = args.work / "registration" / args.actor
    base = read_plate(reg, "body-front")
    for action in args.actions:
        names = ["body-front"]
        if (reg / ("mid-" + action + ".npz")).exists():
            names.append("mid-" + action)
        names.append(action)
        if action == "wave" and all(
            (reg / (n + ".npz")).is_file() for n in ("quarter-wave", "upper-wave")
        ):
            names = ["body-front", "quarter-wave", "mid-wave", "upper-wave", "wave"]
        frames = [
            aligned_frame(base, read_arm_plate(reg, name, action), name == "body-front")
            for name in names
        ]
        out = args.output / args.actor / action
        out.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as folder:
            for step in range(17):
                pos = step * (len(frames) - 1) / 16
                seg = min(int(pos), len(frames) - 2)
                t = pos - seg
                a, b = frames[seg : seg + 2]
                if t == 0:
                    im = a.image
                elif t == 1:
                    im = b.image
                else:
                    joints = interpolate_bones(a.joints, b.joints, t)
                    wa, wb = a.warp(joints), b.warp(joints)
                    im = infer(args.rife, args.model, wa, wb, t, Path(folder))
                cv2.imwrite(str(out / f"{step:02d}.png"), im)
        (out / "candidate.json").write_text(
            json.dumps(
                {
                    "photographs": names,
                    "subdivisions": 16,
                    "registration": "shoulder, elbow, wrist and distal hand rotated before RIFE v4.6",
                }
            )
            + "\n"
        )
        print(args.actor, action, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("actor")
    p.add_argument("actions", nargs="+")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--rife", type=Path, required=True)
    p.add_argument("--model", type=Path, required=True)
    author(p.parse_args())
