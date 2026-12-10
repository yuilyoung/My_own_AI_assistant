"""Bake inverse UV offsets for the three layered portraits' pitch and yaw keyforms.

Run with NumPy and Pillow. All control points are in the 360-unit stage of the
original drawing. Colour 0.5 is zero displacement in SVG feDisplacementMap.
"""

from pathlib import Path

import numpy as np
from PIL import Image

OUTPUT = Path(__file__).resolve().parents[1] / "apps/web/src/portraits"
# Horizontal centre, crown and chin heights, and half-width across the temples.
HEADS = {"hana": (181, 5, 121, 60), "isol": (181, 4, 141, 64), "seorin": (186, 6, 89, 43)}
# The whorl, hairline, brow, cheeks/nose, lips, jaw and collar have
# different depths. Offsets outside the original head ease to zero.
ROWS = np.array([-0.3, -0.10, 0, 0.12, 0.34, 0.54, 0.67, 0.79, 0.89, 1.0, 1.17, 1.36])
PITCH = np.array([0, 0, 0.006, 0.045, 0.123, 0.165, 0.185, 0.159, 0.115, 0.035, 0.005, 0])
YAW = np.array([0, 0, 0.010, 0.033, 0.060, 0.085, 0.12, 0.09, 0.062, 0.035, 0, 0])


def bake(character, rig, turn):
    centre, crown, chin, half_width = rig
    height = chin - crown
    output_y, output_x = np.mgrid[:360, :360] + 0.5
    sx, sy = output_x, output_y
    # Invert the authored forward keyform at each destination texel. The
    # texture is sampled once by the browser, with all facial layers together.
    for _ in range(18):
        x = (sx - centre) / half_width
        y = (sy - crown) / height
        edge = np.clip((1.36 - np.abs(x)) / 0.43, 0, 1)
        edge = edge * edge * (3 - 2 * edge)
        face = np.exp(-1.5 * x**2)
        if turn == "pitch":
            dy = height * np.interp(y, ROWS, PITCH) * (0.27 + 0.73 * face)
            dx = -x * half_width * 0.065 * np.exp(-(((y - 0.87) / 0.25) ** 2))
        else:
            dx = height * np.interp(y, ROWS, YAW) * (0.16 + 0.84 * face)
            dy = 0.019 * height * x * np.exp(-(((y - 0.64) / 0.29) ** 2))
        sx, sy = output_x - edge * dx, output_y - edge * dy
    rgb = np.full((360, 360, 3), 128, np.uint8)
    for channel, offset in enumerate((sx - output_x, sy - output_y)):
        rgb[..., channel] = np.rint(np.clip(0.5 + offset / 56, 0, 1) * 255)
    Image.fromarray(rgb).save(OUTPUT / character / f"turn-{turn}.png", optimize=True)


if __name__ == "__main__":
    for actor, profile in HEADS.items():
        for axis in ("pitch", "yaw"):
            bake(actor, profile, axis)
