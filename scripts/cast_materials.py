"""Derive a relightable skin colour atlas from a single studio portrait."""

import io

import numpy as np
from PIL import Image, ImageFilter


def skin_atlas(portrait, landmarks):
    # Sample both cheeks away from the lip, hair and nostril. These samples
    # establish a white balance and exposure for this particular person.
    width, height = portrait.size
    rgb = np.asarray(portrait, dtype=np.float32) / 255
    linear = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    luminance = linear @ [0.2126, 0.7152, 0.0722]
    chroma = np.asarray(portrait.convert("YCbCr"), dtype=np.float32)[:, :, 1:]
    cheek = landmarks[[117, 123, 205, 346, 352, 425], :2] * [width, height]
    patches = [(slice(int(y) - 3, int(y) + 4), slice(int(x) - 3, int(x) + 4)) for x, y in cheek]
    reference = np.median(np.concatenate([luminance[p].ravel() for p in patches]))
    skin_chroma = np.median(np.concatenate([chroma[p].reshape(-1, 2) for p in patches]), axis=0)
    colour_distance = np.sum(((chroma - skin_chroma) / [9, 13]) ** 2, axis=2)
    weight = np.exp(-0.5 * colour_distance) * np.clip((luminance / reference - 0.25) * 2, 0, 1)

    def diffuse(values):
        image = Image.fromarray(np.rint(np.clip(values, 0, 1) * 255).astype(np.uint8))
        return np.asarray(image.filter(ImageFilter.GaussianBlur(width * 0.047)), dtype=float) / 255

    # Estimate only broad illumination. Removing it in linear light preserves
    # pores, makeup and the lid/lip creases when the scene adds directional light.
    confidence = diffuse(weight)
    incident = diffuse(luminance * weight) / np.maximum(confidence, 1e-4)
    # Remove part of the original studio key's left/right falloff separately.
    # The scene's window light can then fall on either side of the same face.
    cheek_light = [
        np.mean([np.mean(luminance[p]) for p in side]) for side in (patches[:3], patches[3:])
    ]
    cheek_x = [np.mean(side[:, 0]) for side in (cheek[:3], cheek[3:])]
    studio_key = np.interp(np.arange(width), cheek_x, np.log(cheek_light))
    balance = np.exp(0.5 * (np.mean(np.log(cheek_light)) - studio_key))
    compensation = np.clip((reference / np.maximum(incident, 1e-4)) ** 0.5 * balance, 0.83, 1.22)
    gain = 1 + (compensation - 1) * np.clip(confidence / 0.42, 0, 1)
    lit = np.clip(linear * gain[:, :, None], 0, 1)
    srgb = np.where(lit <= 0.0031308, 12.92 * lit, 1.055 * lit ** (1 / 2.4) - 0.055)
    result = Image.fromarray(np.rint(srgb * 255).astype(np.uint8))
    stream = io.BytesIO()
    result.save(stream, "JPEG", quality=94, subsampling=0)
    return stream.getvalue()


def roughness(material):
    if material in ("portrait", "HandSkin"):
        return 0.62
    if material in ("Hairline", "Groom fibers"):
        return 0.53
    if material in ("623a3e", "d6c8b6", "a66e70"):
        return 0.42
    # Yarn and woven outerwear scatter light over a broader lobe than skin.
    return 0.88 if "-" in material else 0.82
