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


def _s15f16(x: float) -> bytes:
    return round(x * 65536).to_bytes(4, "big", signed=True)


def _tag_xyz(xyz: tuple[float, float, float]) -> bytes:
    return b"XYZ \0\0\0\0" + b"".join(_s15f16(v) for v in xyz)


def display_p3_icc() -> bytes:
    """An ICC v2 display profile for Display P3 (the colour space of iPhone photographs),
    built here from its published definition: DCI-P3 primaries (x, y) R 0.680 0.320,
    G 0.265 0.690, B 0.150 0.060, D65 white, and the sRGB tone curve. Colourants are adapted
    to the D50 connection space with the Bradford transform, as ICC requires."""
    xy = np.array([[0.680, 0.320], [0.265, 0.690], [0.150, 0.060]])
    w_xy = (0.3127, 0.3290)
    to_xyz = lambda x, y: np.array([x / y, 1.0, (1 - x - y) / y])  # noqa: E731
    prim = np.stack([to_xyz(x, y) for x, y in xy], axis=1)
    white = to_xyz(*w_xy)
    m = prim * np.linalg.solve(prim, white)  # RGB -> XYZ (D65)
    bradford = np.array(
        [[0.8951, 0.2664, -0.1614], [-0.7502, 1.7135, 0.0367], [0.0389, -0.0685, 1.0296]]
    )
    d50 = np.array([0.9642, 1.0, 0.8249])
    cone = np.diag((bradford @ d50) / (bradford @ white))
    adapt = np.linalg.solve(bradford, cone @ bradford)
    cols = adapt @ m  # columns: R, G, B colourants in D50
    # parametricCurveType, function 3: the sRGB curve.
    para = (
        b"para\0\0\0\0"
        + (3).to_bytes(2, "big")
        + b"\0\0"
        + b"".join(_s15f16(v) for v in (2.4, 1 / 1.055, 0.055 / 1.055, 1 / 12.92, 0.04045))
    )
    desc_text = b"Display P3 (test)\0"
    desc = (
        b"desc\0\0\0\0"
        + len(desc_text).to_bytes(4, "big")
        + desc_text
        + b"\0" * 8
        + b"\0" * 3
        + b"\0" * 67  # no Unicode, no ScriptCode
    )
    cprt = b"text\0\0\0\0" + b"No copyright: generated for tests\0"
    tags = [
        (b"desc", desc),
        (b"cprt", cprt),
        (b"wtpt", _tag_xyz(tuple(d50))),
        (b"rXYZ", _tag_xyz(tuple(cols[:, 0]))),
        (b"gXYZ", _tag_xyz(tuple(cols[:, 1]))),
        (b"bXYZ", _tag_xyz(tuple(cols[:, 2]))),
        (b"rTRC", para),
        (b"gTRC", para),
        (b"bTRC", para),
    ]
    table_len = 4 + 12 * len(tags)
    offset = 128 + table_len
    table, body = [len(tags).to_bytes(4, "big")], b""
    for sig, data in tags:
        data += b"\0" * (-len(data) % 4)
        table.append(sig + (offset + len(body)).to_bytes(4, "big") + len(data).to_bytes(4, "big"))
        body += data
    size = 128 + table_len + len(body)
    header = (
        size.to_bytes(4, "big")
        + b"\0\0\0\0"
        + bytes([2, 0x10, 0, 0])
        + b"mntrRGB XYZ "
        + bytes(12)
        + b"acsp"
        + bytes(4)
        + bytes(4)
        + bytes(8)
        + bytes(8)
        + bytes(4)
        + b"".join(_s15f16(v) for v in d50)
        + bytes(4)
        + bytes(16)
        + bytes(28)
    )
    assert len(header) == 128
    return header + b"".join(table) + body
