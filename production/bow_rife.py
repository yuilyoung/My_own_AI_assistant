"""Run RIFE 4.6 between anatomically aligned photographic upper-body exposures."""

import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np


class BowRife:
    def __init__(self, binary, model):
        self.binary = Path(binary).resolve()
        self.model = Path(model).resolve()
        if not self.binary.is_file() or not self.model.is_dir():
            raise ValueError("Supply the RIFE ncnn executable and v4.6 model directory")
        self.tmp = tempfile.TemporaryDirectory(prefix="bow-photo-rife-")
        self.root = Path(self.tmp.name)
        self.inputs = (self.root / "earlier.png", self.root / "later.png")
        self.dest = self.root / "inferred.png"
        self.calls = 0
        self.flow = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
        self.flow.setFinestScale(0)

    def __call__(self, a, b, q):
        if q <= 0.005:
            return a
        if q >= 0.995:
            return b
        height, width = a.shape[:2]
        # The ncnn image reader on CPU requires aligned sizes; pad fixed studio
        # pixels below and right, then discard padding after temporal inference.
        dh, dw = (-height) % 32, (-width) % 32
        for path, frame in zip(self.inputs, (a, b)):
            frame = cv2.copyMakeBorder(
                np.rint(frame).clip(0, 255).astype("uint8"),
                0,
                dh,
                0,
                dw,
                cv2.BORDER_REPLICATE,
            )
            if not cv2.imwrite(str(path), frame, [cv2.IMWRITE_PNG_COMPRESSION, 1]):
                raise OSError(f"Could not write RIFE input {path}")
        ret = subprocess.run(
            [
                str(self.binary),
                "-0",
                str(self.inputs[0]),
                "-1",
                str(self.inputs[1]),
                "-o",
                str(self.dest),
                "-s",
                f"{q:.7f}",
                "-m",
                str(self.model),
                "-g",
                "-1",
                "-j",
                "1:2:1",
            ],
            capture_output=True,
        )
        if ret.returncode:
            raise RuntimeError(ret.stderr.decode(errors="replace"))
        result = cv2.imread(str(self.dest))
        if result is None or result.shape[:2] != (height + dh, width + dw):
            raise RuntimeError("RIFE produced an incomplete frame")
        self.calls += 1
        center = result[:height, :width]
        gray = cv2.cvtColor(center, cv2.COLOR_BGR2GRAY)
        xx, yy = np.meshgrid(
            np.arange(width, dtype=np.float32), np.arange(height, dtype=np.float32)
        )
        choices = []
        for frame in (a, b):
            source = frame.astype(np.uint8)
            uv = self.flow.calc(gray, cv2.cvtColor(source, cv2.COLOR_BGR2GRAY), None)
            aligned = cv2.remap(
                source,
                xx + uv[:, :, 0],
                yy + uv[:, :, 1],
                cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_REPLICATE,
            ).astype(np.float32)
            # Detail can only be restored from a source that agrees on which
            # photographed surface is visible at the RIFE-predicted location.
            discrepancy = np.mean(np.abs(aligned - center), axis=2)
            trust = np.clip((11.0 - cv2.blur(discrepancy, (5, 5))) / 9.0, 0, 1)
            detail = aligned - cv2.GaussianBlur(aligned, (0, 0), 1.2)
            choices.append((detail, trust))
        high = center.astype(np.float32) - cv2.GaussianBlur(center.astype(np.float32), (0, 0), 1.2)
        da, wa = choices[0]
        db, wb = choices[1]
        trust_a = wa * (1 - q)
        trust_b = wb * q
        boost = (da - high) * trust_a[:, :, None] + (db - high) * trust_b[:, :, None]
        return np.clip(center + np.clip(boost, -8.0, 8.0) * 0.50, 0, 255)
