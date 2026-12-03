"""Measure full-body and facial landmarks in the supplied studio photographs."""

import argparse
import hashlib
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from studio import studio_background

cv2.setNumThreads(1)
SIZE = (384, 640)


def studio_frame(path):
    photo = cv2.imread(str(path))
    width = round(photo.shape[1] * SIZE[1] / photo.shape[0])
    scaled = cv2.resize(photo, (width, SIZE[1]), interpolation=cv2.INTER_AREA)
    pad = max(0, (SIZE[0] - width + 1) // 2)
    padded = cv2.copyMakeBorder(scaled, 0, 0, pad, pad, cv2.BORDER_REPLICATE)
    left = (padded.shape[1] - SIZE[0]) // 2
    return padded[:, left : left + SIZE[0]]


def detect(path, cache, detector, face_mesh):
    im = studio_frame(path)
    pose = detector.process(cv2.cvtColor(im, cv2.COLOR_BGR2RGB))
    if pose.pose_landmarks is None:
        raise RuntimeError(f"Cannot measure full-body landmarks for {path}")
    joints = np.array(
        [(p.x * SIZE[0], p.y * SIZE[1]) for p in pose.pose_landmarks.landmark],
        np.float32,
    )
    probability = np.clip(pose.segmentation_mask, 0, 1)
    neck = joints[[11, 12]].mean(0)
    center = joints[0]
    span = max(36, abs(joints[11, 0] - joints[12, 0]) * 0.6)
    # Keep the crop square to preserve eye and mouth geometry.
    x0, y0 = np.maximum([0, 0], np.floor(center - span)).astype(int)
    x1, y1 = np.minimum(SIZE, np.ceil(center + span)).astype(int)
    face = face_mesh.process(
        cv2.cvtColor(cv2.resize(im[y0:y1, x0:x1], (384, 384)), cv2.COLOR_BGR2RGB)
    )
    if face.multi_face_landmarks:
        pts = np.array(
            [
                (x0 + p.x * (x1 - x0), y0 + p.y * (y1 - y0))
                for p in face.multi_face_landmarks[0].landmark
            ],
            np.float32,
        )
    else:
        pts = np.empty((0, 2), np.float32)
    ys, xs = np.nonzero(probability > 0.65)
    print(
        path.parent.name,
        path.stem,
        "face",
        len(pts),
        "body",
        int(xs.min()),
        int(ys.min()),
        int(xs.max()),
        int(ys.max()),
        "shoulder",
        neck.round(1).tolist(),
        flush=True,
    )
    if not len(pts) and path.stem == "body-front":
        raise RuntimeError(f"Front face not measured: {path}")
    depth = (
        np.array(
            [-p.z * (x1 - x0) for p in face.multi_face_landmarks[0].landmark],
            np.float32,
        )
        if len(pts)
        else np.zeros(0, np.float32)
    )
    matte = np.clip((probability - 0.035) / 0.91, 0, 1)
    background = studio_background(im, matte, joints)
    np.savez_compressed(
        cache,
        source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        image=np.rint(im * matte[:, :, None] + background * (1 - matte[:, :, None])).astype(
            "uint8"
        ),
        original=im,
        background=background,
        face_depth=depth,
        alpha=(probability * 255).astype("uint8"),
        joints=joints,
        face=pts,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("work", type=Path)
    parser.add_argument("actor", nargs="+")
    args = parser.parse_args()
    with (
        mp.solutions.pose.Pose(
            static_image_mode=True,
            model_complexity=1,
            enable_segmentation=True,
            min_detection_confidence=0.38,
        ) as detector,
        mp.solutions.face_mesh.FaceMesh(
            static_image_mode=True, refine_landmarks=True, min_detection_confidence=0.28
        ) as face_mesh,
    ):
        for actor in args.actor:
            out = args.work / "registration" / actor
            out.mkdir(parents=True, exist_ok=True)
            for basename in (
                "body-front",
                "bow",
                "mid-bow",
                "mid-high-bow",
                "medium-bow",
                "medium-high-bow",
                "mid-wave",
                "wave",
                "quarter-wave",
                "upper-wave",
                "quarter-point",
                "upper-point",
                "mid-point",
                "point",
            ):
                path = args.work / "refs" / actor / (basename + ".png")
                cache = out / (basename + ".npz")
                if not path.is_file():
                    continue
                fingerprint = hashlib.sha256(path.read_bytes()).hexdigest()
                if not args.force and cache.is_file():
                    with np.load(cache) as stored:
                        if (
                            "source_sha256" in stored
                            and "face_depth" in stored
                            and stored["source_sha256"].item() == fingerprint
                        ):
                            continue
                detect(path, cache, detector, face_mesh)
