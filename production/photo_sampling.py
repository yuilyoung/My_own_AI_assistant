"""Sample the registered photographic exposure with a fixed optical footprint."""

import cv2
import numpy as np


class Photograph:
    def __init__(self, work, actor, name, data):
        image = cv2.imread(str(work / "refs" / actor / (name + ".png")))
        if image is None:
            raise ValueError(f"Missing photographic source {actor}/{name}")
        h, w = data["alpha"].shape
        width = round(image.shape[1] * h / image.shape[0])
        # Preserve the pixel centers and pad of the registration camera. Filter
        # the original before subpixel camera motion samples the sensor grid.
        fine = cv2.resize(image, (2 * width, 2 * h), interpolation=cv2.INTER_AREA)
        pad = max(0, (w - width + 1) // 2)
        left = (width + 2 * pad - w) // 2
        fine = cv2.copyMakeBorder(fine, 0, 0, 2 * pad, 2 * pad, cv2.BORDER_REPLICATE)
        fine = fine[:, 2 * left : 2 * (left + w)]
        fine = cv2.GaussianBlur(fine.astype(np.float32), (9, 9), 1.30)
        # The registered resting picture is also the poster and live-mouth
        # carrier. Match the low-frequency tone of that capture without adding
        # its aliased hair or woven-fabric frequencies to the fine sensor.
        v, u = np.mgrid[:h, :w].astype(np.float32)
        rest = cv2.remap(fine, 2 * u + 0.5, 2 * v + 0.5, cv2.INTER_LINEAR)
        correction = cv2.GaussianBlur(
            data["original"].astype(np.float32) - rest, (7, 7), 1.1
        )
        self.fine = np.clip(
            fine
            + cv2.resize(correction, (2 * w, 2 * h), interpolation=cv2.INTER_CUBIC),
            0,
            255,
        )
        self.fine = np.uint8(np.rint(self.fine))
        self.detail = data["original"].astype(np.float32) - cv2.remap(
            self.fine, 2 * u + 0.5, 2 * v + 0.5, cv2.INTER_LINEAR
        )
        self.rest_exposure = 0.0
        self.rest = data["image"]
        self.alpha = data["alpha"].astype(np.float32) / 255

    def sample(self, uv, expression=None):
        image = cv2.remap(self.fine, uv * 2 + 0.5, None, cv2.INTER_LINEAR)
        if self.rest_exposure > 0:
            detail = cv2.remap(self.detail, uv, None, cv2.INTER_LINEAR)
            image = np.uint8(
                np.clip(np.rint(image + detail * self.rest_exposure), 0, 255)
            )
        if expression is None or expression is self.rest:
            return image
        delta = cv2.subtract(expression, self.rest, dtype=cv2.CV_16S)
        change = cv2.remap(delta, uv, None, cv2.INTER_LINEAR)
        return np.uint8(np.clip(image.astype(np.int16) + change, 0, 255))
