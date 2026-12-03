"""Recover the common studio wall/floor while preserving photographic contact shadows."""

import cv2
import numpy as np


def studio_background(image, alpha, joints):
    h, w = alpha.shape
    xx = np.arange(w)
    left = np.zeros((h, 3), np.float32)
    right = left.copy()
    free = cv2.dilate((alpha > 0.10).astype("uint8"), np.ones((13, 13), np.uint8)) == 0
    for i in range(h):
        common = free[i] & (xx >= w * 0.14) & (xx <= w * 0.87)
        for out, test in [(left, xx < w * 0.44), (right, xx > w * 0.57)]:
            samples = image[i, common & test]
            if len(samples) < 4:
                samples = image[i, common]
            out[i] = np.median(samples, axis=0) if len(samples) else image[i, w // 8]
    left = cv2.GaussianBlur(left[:, None], (1, 17), 4)
    right = cv2.GaussianBlur(right[:, None], (1, 17), 4)
    f = (xx / w - 0.24) / 0.52
    wall = np.clip(left * (1 - f[None, :, None]) + right * f[None, :, None], 0, 255).astype(
        np.float32
    )
    # Recover source contact darkness on the floor, without copying a faint second
    # outline when the knees or torso move. Only original shoe-floor pixels qualify.
    yy, xx = np.mgrid[:h, :w]
    foot = joints[[31, 32]].mean(0)
    ank = joints[[27, 28]].mean(0)
    zone = np.exp(-(((xx - foot[0]) / 76) ** 2) - ((yy - foot[1]) / 22) ** 2) * np.clip(
        (yy - ank[1]) / 21, 0, 1
    )
    delta = np.minimum(image.astype(np.float32) - wall, 0)
    return np.clip(wall + delta * zone[:, :, None] * (1 - alpha[:, :, None]), 0, 255).astype(
        "uint8"
    )
