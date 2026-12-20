"""Synthetic photographs with known properties, generated in memory.

Never real photographs: tests must not depend on private data.
"""

from __future__ import annotations

import io

import numpy as np
from PIL import Image, ImageCms

GPS_IFD = 0x8825
ORIENTATION = 0x0112


def quadrants(width: int = 400, height: int = 300) -> Image.Image:
    """Four flat colours: top-left red, top-right green, bottom-left blue, bottom-right white.

    Orientation tests can check where each colour ends up.
    """
    a = np.zeros((height, width, 3), dtype=np.uint8)
    h2, w2 = height // 2, width // 2
    a[:h2, :w2] = (220, 30, 30)
    a[:h2, w2:] = (30, 200, 60)
    a[h2:, :w2] = (30, 60, 220)
    a[h2:, w2:] = (250, 250, 250)
    return Image.fromarray(a, "RGB")


def jpeg_bytes(
    img: Image.Image, *, orientation: int | None = None, gps: bool = False, quality: int = 95
) -> bytes:
    exif = Image.Exif()
    if orientation is not None:
        exif[ORIENTATION] = orientation
    if gps:
        exif[GPS_IFD] = {
            1: "N",
            2: (51.0, 30.0, 26.0),
            3: "W",
            4: (0.0, 7.0, 39.0),
        }
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality, exif=exif.tobytes())
    return buf.getvalue()


def png_bytes(img: Image.Image, *, icc: bytes | None = None) -> bytes:
    buf = io.BytesIO()
    kwargs = {"icc_profile": icc} if icc else {}
    img.save(buf, format="PNG", **kwargs)
    return buf.getvalue()


def srgb_icc() -> bytes:
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))
    return profile.tobytes()


def transparent_square(size: int = 200) -> Image.Image:
    """Opaque black square in the centre of a fully transparent canvas."""
    a = np.zeros((size, size, 4), dtype=np.uint8)
    q = size // 4
    a[q:-q, q:-q] = (0, 0, 0, 255)
    return Image.fromarray(a, "RGBA")


def gif_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (10, 10), "red").save(buf, format="GIF")
    return buf.getvalue()
