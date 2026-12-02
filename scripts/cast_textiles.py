"""Make seamless sRGB cloth swatches for the original companion wardrobes."""

from functools import lru_cache
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

TEXTILES = Path(__file__).resolve().parents[1] / "assets/cast3d/textiles"


def garment_swatch(character, color):
    """Tile an original textile study, retaining yarn variation under the garment's dye."""
    with Image.open(TEXTILES / f"{character}.jpg") as study:
        # Enlarged stitches read at waist-up viewing distances. Fine woven cloth
        # has more crossings in the same area than a sweater or ribbed cardigan.
        size = 156 if character in {"jihu", "hyeonu"} else 252
        x = (study.width - size) // 2
        crop = study.crop((x, x, x + size, x + size)).resize((256, 256), Image.Resampling.LANCZOS)
        data = np.array(crop, dtype=float)
    # Match opposite edge colors without flipping a diagonal weave or reversing a knit.
    for axis in (0, 1):
        edges = np.swapaxes(data, 0, axis)
        edge = (edges[0] + edges[-1]) / 2
        low, high = edge - edges[0], edge - edges[-1]
        for i in range(8):
            fade = (1 - i / 8) ** 2
            edges[i] += low * fade
            edges[-i - 1] += high * fade
    reference = np.median(data, axis=(0, 1))
    dye = np.array([int(color[i : i + 2], 16) for i in (0, 2, 4)])
    # Preserve yarn contrast on dark cloth while keeping slight hue differences.
    relative = (np.clip(data, 0, 255) + 12) / (reference + 12)
    swatch = np.clip(dye * relative**0.82, 0, 255).astype("uint8")
    output = BytesIO()
    Image.fromarray(swatch).save(output, "JPEG", quality=93, subsampling=0)
    return output.getvalue()


@lru_cache(maxsize=None)
def textile_swatch(color: str, weave: str, character: str | None = None) -> bytes:
    """Render the thread crossings at a scale suitable for repeated torso/sleeve UVs."""
    if character is not None:
        return garment_swatch(character, color)
    size = 256
    y, x = np.indices((size, size), dtype=float) / size
    # A whole number of warp and weft cycles keeps the image tileable.
    phase = 2 * np.pi
    if weave == "knit":
        column = (x * 11) % 1 - 0.5
        course = (y * 15 - 1.38 * np.abs(column)) % 1
        yarn = np.cos(phase * course) * 0.5 + 0.5
        shadow = np.exp(-(((np.abs(column) - 0.49) / 0.09) ** 2))
        light = 0.94 + 0.115 * yarn - 0.13 * shadow
    elif weave == "twill":
        # Two-over-one diagonal with a finer transverse weft.
        light = 1 + 0.042 * np.cos(phase * (25 * x - 25 * y))
        light += 0.02 * np.cos(phase * (42 * x + 2 * y)) * np.cos(phase * 31 * y)
    elif weave == "silk":
        light = 1 + 0.028 * np.cos(phase * (37 * x + 18 * y))
    else:
        warp = np.cos(phase * 32 * x)
        weft = np.cos(phase * 27 * y)
        light = 1 + 0.033 * warp + 0.025 * weft + 0.025 * warp * weft
    light += 0.013 * np.sin(phase * (2 * x + 3 * y)) + 0.009 * np.sin(phase * (7 * x - 5 * y))
    rgb = np.array([int(color[i : i + 2], 16) for i in (0, 2, 4)])
    img = Image.fromarray(np.clip(rgb * light[..., None], 0, 255).astype("uint8"))
    out = BytesIO()
    img.save(out, "JPEG", quality=89, subsampling=0)
    return out.getvalue()


def hand_skin_swatch(portrait: Image.Image, cheek_uv: tuple[float, float]) -> tuple[bytes, str]:
    """Use the character's cheek albedo for palms, knuckles, and finger pads."""
    from PIL import ImageFilter

    px, py = np.array(cheek_uv) * np.array(portrait.size)
    radius = round(portrait.width * 0.028)
    patch = portrait.crop((px - radius, py - radius, px + radius, py + radius)).convert("RGB")
    field = np.asarray(patch.resize((256, 256), Image.Resampling.BICUBIC), dtype=float)
    low = np.asarray(
        patch.resize((256, 256), Image.Resampling.BICUBIC).filter(ImageFilter.GaussianBlur(14)),
        dtype=float,
    )
    tone = np.median(field, axis=(0, 1))
    # A single atlas: palm on the left, fingers on the right. Fold depth is
    # shallow so creases pick up the live light rather than appearing drawn on.
    y, u = np.indices((256, 256), dtype=float) / 255
    x = (u * 2) % 1
    palm = u < 0.5
    folds = np.zeros_like(u)
    for start, slope, curve in ((0.37, -0.24, 0.23), (0.47, 0.19, -0.14), (0.73, -0.42, -0.17)):
        d = y - (start + slope * x + curve * x**2)
        folds += np.exp(-((d / 0.010) ** 2)) * np.sin(np.pi * x) ** 0.7
    joints = np.exp(-(((y - 0.41 - 0.027 * np.cos(2 * np.pi * x)) / 0.021) ** 2))
    joints += np.exp(-(((y - 0.71 + 0.020 * np.cos(2 * np.pi * x)) / 0.016) ** 2))
    flush = np.where(palm, 0.35 * np.cos(2 * np.pi * x) ** 2, np.exp(-(((y - 0.84) / 0.19) ** 2)))
    base = tone + 0.8 * (field - low) + 0.16 * (low - tone)
    base += flush[..., None] * np.array((7.0, -1.0, -0.5))
    base *= 1 - np.where(palm, folds, joints)[..., None] * 0.060
    image = Image.fromarray(np.clip(base, 0, 255).astype("uint8"))
    data = BytesIO()
    image.save(data, "JPEG", quality=92, subsampling=0)
    nail = np.clip(tone * (0.79, 0.74, 0.76) + (45, 46, 51), 0, 255).astype(int)
    return data.getvalue(), "".join(f"{channel:02x}" for channel in nail)
