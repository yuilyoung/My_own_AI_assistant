"""Fit dimensional hair and a crown to each project-owned portrait."""

import math

import numpy as np


def scalp_depth(y):
    levels = [0, 0.015, 0.045, 0.085, 0.15, 0.23, 0.32, 0.40, 0.47, 0.525, 0.55]
    depth = np.interp(y, levels, [0.10, 0.33, 0.56, 0.75, 0.90, 1, 1, 1, 0.88, 0.55, 0.06])
    shift = np.interp(
        y, levels, [0.085, 0.071, 0.058, 0.045, 0.025, 0.011, 0.0, -0.003, -0.005, -0.001, 0]
    )
    return 0.194 * depth, shift


def add_hair(m, c, base):
    """Lift the photographed hairline onto a scalp and continue the groom around its back."""
    import io

    from PIL import Image, ImageDraw, ImageFilter

    # Guides in the 320-unit reference square isolate the hair from ears, eyebrows,
    # lapels and shoulders. The plate itself supplies fine strands along each edge.
    guides = {
        "hana": (
            [
                (18, 6),
                (140, 0),
                (202, 0),
                (258, 61),
                (268, 158),
                (282, 242),
                (301, 280),
                (281, 280),
                (237, 261),
                (210, 236),
                (204, 320),
                (107, 320),
                (30, 320),
                (31, 281),
                (49, 216),
                (52, 103),
            ],
            [
                (76, 121),
                (83, 119),
                (92, 154),
                (106, 134),
                (122, 112),
                (142, 113),
                (147, 127),
                (164, 135),
                (177, 113),
                (196, 112),
                (217, 137),
                (228, 153),
                (236, 117),
                (246, 122),
                (241, 174),
                (221, 178),
                (210, 212),
                (211, 320),
                (111, 320),
                (118, 212),
                (104, 182),
                (85, 169),
            ],
            276,
            0.024,
            0.013,
        ),
        "isol": (
            [
                (40, 6),
                (141, 0),
                (193, 0),
                (242, 30),
                (264, 85),
                (251, 166),
                (248, 198),
                (222, 222),
                (101, 222),
                (81, 197),
                (69, 144),
                (72, 75),
            ],
            [
                (90, 145),
                (101, 139),
                (112, 126),
                (121, 119),
                (132, 104),
                (131, 73),
                (160, 52),
                (183, 68),
                (193, 94),
                (202, 115),
                (219, 131),
                (234, 143),
                (235, 166),
                (216, 201),
                (213, 224),
                (109, 224),
                (110, 197),
                (93, 174),
            ],
            168,
            0.028,
            0.013,
        ),
        "seorin": (
            [
                (37, 5),
                (140, 0),
                (198, 0),
                (249, 41),
                (269, 94),
                (276, 171),
                (284, 221),
                (249, 237),
                (89, 240),
                (42, 224),
                (40, 178),
                (39, 115),
            ],
            [
                (95, 152),
                (111, 133),
                (122, 111),
                (128, 78),
                (142, 59),
                (168, 48),
                (189, 52),
                (211, 76),
                (221, 104),
                (229, 141),
                (236, 132),
                (243, 117),
                (251, 124),
                (244, 171),
                (232, 183),
                (216, 177),
                (214, 200),
                (209, 220),
                (211, 241),
                (115, 242),
                (115, 214),
                (103, 193),
            ],
            231,
            0.041,
            0.019,
        ),
        "doyun": (
            [
                (46, 0),
                (259, 0),
                (269, 67),
                (258, 125),
                (236, 169),
                (222, 201),
                (104, 203),
                (87, 172),
                (66, 136),
                (54, 87),
            ],
            [
                (77, 122),
                (86, 125),
                (93, 151),
                (100, 131),
                (111, 121),
                (125, 118),
                (142, 102),
                (148, 65),
                (159, 52),
                (172, 57),
                (176, 92),
                (171, 116),
                (163, 125),
                (180, 119),
                (207, 115),
                (225, 128),
                (228, 145),
                (235, 124),
                (249, 122),
                (242, 170),
                (226, 179),
                (215, 202),
                (107, 205),
                (98, 176),
                (82, 166),
            ],
            167,
            0.032,
            0.017,
        ),
        "jihu": (
            [
                (53, 0),
                (258, 0),
                (277, 65),
                (272, 111),
                (253, 147),
                (237, 187),
                (222, 211),
                (102, 211),
                (84, 174),
                (62, 144),
                (48, 83),
            ],
            [
                (81, 130),
                (96, 133),
                (100, 149),
                (104, 130),
                (114, 120),
                (136, 117),
                (146, 105),
                (140, 80),
                (146, 62),
                (164, 53),
                (182, 59),
                (187, 77),
                (181, 96),
                (187, 114),
                (207, 119),
                (225, 123),
                (231, 147),
                (235, 135),
                (243, 129),
                (242, 172),
                (232, 181),
                (219, 211),
                (105, 212),
                (96, 178),
                (83, 168),
            ],
            180,
            0.048,
            0.022,
        ),
        "hyeonu": (
            [
                (60, 0),
                (240, 0),
                (259, 55),
                (257, 112),
                (240, 164),
                (219, 186),
                (100, 186),
                (77, 156),
                (64, 109),
            ],
            [
                (79, 119),
                (89, 126),
                (99, 148),
                (101, 121),
                (102, 87),
                (117, 66),
                (141, 54),
                (175, 52),
                (193, 59),
                (203, 89),
                (198, 104),
                (191, 115),
                (204, 108),
                (218, 114),
                (231, 144),
                (238, 126),
                (248, 119),
                (243, 170),
                (222, 184),
                (105, 185),
                (83, 161),
            ],
            151,
            0.034,
            0.014,
        ),
    }
    outside, face_opening, nape, wave, layering = guides[c.name]
    plate = m.portrait_image.convert("RGB")
    pixels = np.asarray(plate, dtype=float)
    w, h = plate.size
    matte = Image.new("L", (w, h))
    draw = ImageDraw.Draw(matte)

    def polygon(points, value):
        draw.polygon([(round(x * w / 320), round(y * h / 320)) for x, y in points], fill=value)

    polygon(outside, 255)
    polygon(face_opening, 0)
    # The neutral studio backdrop is lighter than intact locks. A soft matte
    # keeps the antialiased transition on individual bangs and sideburns.
    luma = pixels @ np.array((0.2126, 0.7152, 0.0722))
    dark = np.clip((120.0 - luma) / 23.0, 0, 1)
    alpha = np.asarray(matte.filter(ImageFilter.GaussianBlur(0.55))) * dark
    # Do not sample the contact-sheet border or the gray studio behind
    # wispy sideburns when measuring a cross-section of the skull.
    alpha[:3] = alpha[-2:] = 0
    front_tip = {"doyun": 148, "jihu": 149, "hyeonu": 144}
    if c.masculine:
        alpha[round(h * front_tip[c.name] / 320) :] = 0
    if c.name == "hana":
        # The photo crop ends across the long left curtain. Reconstruct the
        # strand tips before it meets the blazer lapel in the runtime rig.
        py, px = np.mgrid[:h, :w] * np.array([320 / h, 320 / w])[:, None, None]
        left_span = np.clip((px - 28) / 90, 0, 1)
        right_span = np.clip((px - 210) / 91, 0, 1)
        tip = np.where(
            px < 160,
            261 + 42 * np.sin(math.pi * left_span) ** 0.8,
            239 + 33 * np.sin(math.pi * right_span) ** 0.8,
        )
        tip += 3.8 * np.sin(px * 0.37 + 0.30 * np.sin(px * 0.14)) + 1.2 * np.cos(px * 1.9)
        alpha *= np.clip((tip - py) * 0.75, 0, 1)
    shape_measure = alpha.copy()
    # The first 468 fitted vertices describe the face; subsequent rings close
    # the cranium behind it and must not influence the fringe over the eyes.
    face_verts = m.parts["FaceSurface"]["portrait"][0][:468]
    face_points = np.asarray(face_verts) + m.origin["FaceSurface"]
    if c.name == "hana":
        # Fine fringe on the forehead belongs to the diffuse facial surface.
        # Fade the overlying scalp into individual dark tips; carrying any
        # photographed skin forward here makes a second raised brow contour.
        side = np.abs(px - 161)
        edge = (
            49
            + 0.46 * side
            + 3.7 * np.sin(0.77 * px + 0.022 * py)
            + np.clip((67 - luma) * 0.085, -5, 4)
        )
        soft_fringe = np.clip((py - edge) / 20, 0, 1) * np.clip((67 - side) / 16, 0, 1)
        alpha *= 1 - soft_fringe
        # The ear and the hair between adjacent locks share the same dark
        # values. Preserve the cool, low-luminance fibers at the two temples
        # while exposing the warmer helix through their natural outline.
        temples = np.maximum(np.exp(-(((px - 82) / 16) ** 4)), np.exp(-(((px - 238) / 16) ** 4)))
        temples *= np.exp(-(((py - 141) / 29) ** 4))
        strand = np.clip((96 - luma) / 27, 0, 1) * np.clip(
            (24 - (pixels[:, :, 0] - pixels[:, :, 2])) / 14, 0, 1
        )
        alpha = alpha * (1 - temples) + 255 * strand * temples
    # Preserve neighboring photographic colors when mipmaps filter across a
    # cutout. Transparent black produces an artificial rim around fine hair.
    opaque = Image.fromarray(np.rint(alpha).astype("uint8"))
    padding = np.asarray(opaque.filter(ImageFilter.MaxFilter(13))) > 0
    rgba = np.dstack((np.where(padding[:, :, None], pixels, 0), np.maximum(alpha, padding)))
    foreground = Image.fromarray(np.rint(rgba).astype("uint8"))

    def texture(name, image, fmt):
        output = io.BytesIO()
        image.save(output, format=fmt)
        m.texture(
            name,
            output.getvalue(),
            "image/png" if fmt == "PNG" else "image/jpeg",
            alpha=fmt == "PNG",
        )
        return name

    front_mat = texture("Hairline", foreground, "PNG")

    # Fit each horizontal scalp ring to the silhouette of the same projection
    # used for the face. At the temples some cuts expose an ear and split the
    # silhouette; interpolate those missing sections of the underlying scalp.
    valid = (shape_measure > 150) & (luma < 103)
    center_px = m.portrait_uv(0, 1.62)[0] * w
    lo = np.full(h, np.nan)
    hi = np.full(h, np.nan)
    for iy, row in enumerate(valid):
        xs = np.flatnonzero(row)
        if len(xs) >= 4:
            if xs[0] < center_px or iy < h * 0.15:
                lo[iy] = xs[0]
            if xs[-1] > center_px or iy < h * 0.15:
                hi[iy] = xs[-1]
    occupied = np.flatnonzero(np.isfinite(lo) | np.isfinite(hi))
    top, bottom = int(occupied[0]), int(occupied[-1])
    bottom = max(bottom, min(h - 2, round((nape + 10) * h / 320)))
    rows = np.arange(h)
    lo = np.interp(rows, rows[np.isfinite(lo)], lo[np.isfinite(lo)])
    hi = np.interp(rows, rows[np.isfinite(hi)], hi[np.isfinite(hi)])
    edge_padding = max(1, round(w / 320))
    kernel = np.array((1, 2, 3, 2, 1)) / 9
    lo = np.convolve(np.pad(lo, 2, mode="edge"), kernel, mode="valid") - edge_padding
    hi = np.convolve(np.pad(hi, 2, mode="edge"), kernel, mode="valid") + edge_padding
    origin = np.array(m.portrait_uv(0, 0))
    projection = np.column_stack(
        [np.array(m.portrait_uv(1, 0)) - origin, np.array(m.portrait_uv(0, 1)) - origin]
    )
    stage = np.linalg.inv(projection)

    crown_y = (stage @ (np.array((center_px / w, top / h)) - origin))[1]

    def outer_ring(theta, py, distance=0.0):
        """A cross section through the scalp and suspended lengths below the jaw."""
        left = np.interp(py, rows, lo)
        right = np.interp(py, rows, hi)
        px = (left + right) / 2 + (right - left) / 2 * math.sin(theta)
        x, y = stage @ (np.array((px / w, py / h)) - origin)
        # A swept section narrows to the apex; the back continues over the
        # occiput and bends inward to follow the nape.
        dome = math.sqrt(max(0.002, 1 - (max(0, y - 1.61) / max(0.13, crown_y - 1.61)) ** 2))
        rearward = min(1, max(0, (1.65 - y) / 0.38))
        zmid = -0.028 - 0.029 * rearward
        frontal = 0.247 * dome
        if base + 0.15 < y < base + 0.54:
            facial_depth, shift = scalp_depth(y - base)
            frontal = max(frontal, facial_depth + shift - zmid + 0.012)
        plate_y = py * 320 / h
        if c.name in {"hana", "seorin"}:
            # Long curtains turn behind the ear down to the collar. Holding
            # forehead depth down the full length would cut across the cheek
            # when viewed from a three-quarter angle.
            tuck = np.clip((plate_y - 128) / 48, 0, 1)
            tuck = tuck * tuck * (3 - 2 * tuck)
            frontal *= 1 - 0.73 * tuck
        cosine = math.cos(theta)
        # Front fringe rides just above the photographed brow, while the
        # longer curtain sections fall toward the collarbone.
        z = zmid + (frontal if cosine >= 0 else (0.221 - 0.065 * rearward) * dome) * cosine
        if cosine > 0.15 and base + 0.16 < y < base + 0.54:
            # Follow the fitted forehead wherever the fringe passes over skin.
            # This preserves its depth as the head and camera turn away.
            distance_sq = (face_points[:, 0] - x) ** 2 + (face_points[:, 1] - y) ** 2
            near = np.argpartition(distance_sq, 4)[:4]
            nearest = distance_sq[near]
            influence = np.clip((0.051 - math.sqrt(nearest.min())) / 0.020, 0, 1)
            if c.name in {"hana", "seorin"}:
                influence *= np.clip((156 - plate_y) / 26, 0, 1)
            weights = 1 / (nearest + 0.000012)
            skin_depth = np.average(face_points[near, 2], weights=weights)
            z = z * (1 - influence) + (skin_depth + 0.007) * influence
        x += distance * math.sin(theta)
        z += distance * cosine
        return (x, y, z)

    # A split at each ear gives the photographic frontal shell and volumetric
    # back their own UV islands. Both meet at the same world-space vertices.
    levels = np.linspace(top, bottom, 68)
    front_rows, front_uv = [], []
    for py in levels[::-1]:
        ring = [outer_ring(t, py) for t in np.linspace(-math.pi / 2, math.pi / 2, 73)]
        front_rows.append(ring)
        coords = []
        for j, (x, y, _) in enumerate(ring):
            pu, pv = m.portrait_uv(x, y)
            edge = (j - 36) / 36
            # Use intact fibers at the seam instead of stretching gray
            # backdrop pixels at the photographed silhouette over the temple.
            pu -= np.sign(edge) * max(0, (abs(edge) - 0.69) / 0.31) ** 2 * 0.019
            coords.append((pu, pv))
        front_uv.append(coords)
    m.grid("Head", front_mat, front_rows, uv=front_uv)

    # Build a tonal fiber field for the surfaces outside the photograph.
    # Color statistics come from the crown of the same portrait. The
    # strand directions account for the different center parts and curls.
    crown_strip = pixels[round(0.08 * h) : round(0.28 * h), round(0.29 * w) : round(0.71 * w)]
    samples = crown_strip.reshape(-1, 3)
    strand_color = np.median(samples[samples.mean(axis=1) < 95], axis=0)
    sw, sh = 640, 512
    v, u = np.mgrid[0:sh, 0:sw] / np.array([sh - 1, sw - 1])[:, None, None]
    seed = sum(ord(ch) for ch in c.name)
    rng = np.random.default_rng(seed)
    phase = math.tau * (
        u
        + wave * np.sin(4.2 * v + math.tau * u)
        + 0.024 * np.sin(7 * v + seed * 0.37)
        + 0.015 * v * np.cos(math.tau * 2 * u)
    )
    fibers = 1.0 + 0.13 * np.sin(14 * phase + 0.37) + 0.08 * np.sin(39 * phase + v * 2.3)
    fibers += 0.055 * np.sin(113 * phase + 0.4) + 0.055 * np.sin(175 * phase + 2.0)
    fibers += rng.normal(0, 0.024, (sh, sw))
    sheen = 0.16 * np.exp(-(((v - (0.26 + 0.10 * np.sin(phase + 1.8))) / 0.135) ** 2))
    rgb = np.clip(strand_color[None, None, :] * (fibers + sheen)[:, :, None], 0, 255).astype(
        "uint8"
    )
    plate_rows = (top + (bottom - top) * v) * 320 / h
    temple = {"hana": 256, "isol": 144, "seorin": 210, "doyun": 131, "jihu": 136, "hyeonu": 128}[
        c.name
    ]
    rear_tip = nape - (nape - temple) * np.abs(2 * u - 1) ** 2
    rear_tip += 6 * np.sin(phase * 2.0) + 3 * np.sin(phase * 11)
    opac = np.uint8(255 * np.clip((rear_tip - plate_rows) * 0.7, 0, 1))
    back_atlas = Image.fromarray(np.dstack((rgb, opac)))
    back_mat = texture("Groom fibers", back_atlas, "PNG")
    back_rows, back_uv = [], []
    back_angles = np.linspace(math.pi / 2, 1.5 * math.pi, 65)
    for py in levels[::-1]:
        back_rows.append([outer_ring(t, py) for t in back_angles])
        back_uv.append(
            [((t - math.pi / 2) / math.pi, (py - top) / max(1, bottom - top)) for t in back_angles]
        )
    m.grid("Head", back_mat, back_rows, uv=back_uv)

    # Close the small top disk where a short style reaches the source crop.
    # A shallow dome lets the crown remain round in profile.
    apex = np.array([outer_ring(t, top) for t in np.linspace(-math.pi / 2, 1.5 * math.pi, 97)])
    center = (apex.min(axis=0) + apex.max(axis=0)) / 2
    cap_rows, cap_uv = [], []
    for taper in np.linspace(1, 0.005, 6):
        ring = center + (apex - center) * taper
        ring[:, 1] += (1 - taper**2) * min(0.0055, (hi[top] - lo[top]) / w * 0.075)
        cap_rows.append(ring)
        # Continue real crown fibers across the small cropped aperture. A
        # single flat swatch here reads as a detached, dark cap in profile.
        cap_coords = []
        for angle in np.linspace(-math.pi / 2, math.pi * 1.5, 97):
            row = min(h - 1, round(top + h * (0.049 + 0.010 * taper * math.cos(angle))))
            mid = (hi[row] + lo[row]) * 0.5
            px = mid + 0.32 * (hi[row] - lo[row]) * taper * math.sin(angle)
            cap_coords.append((px / w, row / h))
        cap_uv.append(cap_coords)
    m.grid("Head", front_mat, cap_rows, uv=cap_uv)

    # The silhouette is composed of separate surface locks. Their tapered
    # tips lift free of the cap, and curl around the back or down the shoulder.
    for k in range(48):
        a = math.pi * 0.5 + math.pi * k / 47
        start = top + (0.15 + 0.16 * rng.random()) * (bottom - top)
        end = min(bottom, (nape + rng.uniform(-7, 8)) * h / 320)
        if end <= start:
            continue
        ribbon, texcoords = [], []
        sway = wave * rng.uniform(0.7, 1.2)
        halfwidth = rng.uniform(0.018, 0.042)
        for t in np.linspace(1, 0, 21):
            py = start + (end - start) * t
            theta = a + 0.12 * math.sin(math.pi * t + 1.9 * a) + sway * math.sin(7 * t + 3 * a)
            extent = halfwidth * (0.02 + math.sin(math.pi * t) ** 0.67)
            bulge = layering * (0.13 + 0.68 * math.sin(math.pi * t) ** 1.5 + 0.24 * t)
            ribbon.append(
                [
                    outer_ring(theta + s * extent, py, bulge * (1 - 0.55 * abs(s)))
                    for s in (-1, 0, 1)
                ]
            )
            texcoords.append(
                [
                    (
                        ((theta + s * extent - math.pi / 2) / math.pi) % 1,
                        min(0.99, (py - top) / max(1, bottom - top)),
                    )
                    for s in (-1, 0, 1)
                ]
            )
        m.grid("Head", back_mat, ribbon, uv=texcoords)
