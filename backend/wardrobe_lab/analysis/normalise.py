"""Normalisation: turn an uploaded photograph into a comparable working image.

ARCHITECTURE.md, "Normalisation". Steps, in order:

1. Apply the EXIF orientation, so the image is upright.
2. Convert to sRGB using the embedded ICC profile if there is one; otherwise
   the pixels are assumed to be sRGB already.
3. Composite any transparency onto white.
4. Downscale so the long side is at most `long_side` px (OpenCV INTER_AREA).
   Images are never upscaled: that would add pixels without information. A
   smaller source is flagged `low_resolution` instead.

The result carries no metadata: EXIF (including GPS location), ICC and XMP
are all dropped. Any change to what this module outputs for the same input
needs a new NORMALISE_VERSION (AGENTS.md, rule 5).
"""

from __future__ import annotations

import io
from collections.abc import Callable
from dataclasses import dataclass

import cv2
import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageOps, UnidentifiedImageError, features

# Pillow imports ImageCms even when built without LittleCMS (the browser build) and fails
# only on first use, so ask Pillow whether LittleCMS is there.
if features.check_module("littlecms2"):
    from PIL import ImageCms
else:  # pragma: no cover - the browser build
    ImageCms = None  # type: ignore[assignment]

NORMALISE_VERSION = "1.0.0"

#: Formats Pillow may open. Anything else is rejected before decoding.
ACCEPTED_FORMATS = frozenset({"JPEG", "MPO", "PNG", "WEBP", "HEIF"})

#: Refuse images above this size (decompression-bomb guard).
MAX_PIXELS = 100_000_000

try:  # HEIC support only if the optional pillow-heif plugin is installed.
    from pillow_heif import register_heif_opener  # type: ignore[import-not-found]

    register_heif_opener()
except ImportError:  # pragma: no cover - depends on the environment
    pass


class ImageRejected(ValueError):
    """The upload is not an image the Lab can analyse. The message says why."""


@dataclass(frozen=True)
class Normalised:
    """A normalised working image and what was done to produce it."""

    pixels: NDArray[np.uint8]  # H × W × 3, sRGB, RGB order
    source_format: str
    source_width: int  # after orientation
    source_height: int
    scale_factor: float  # working / source, ≤ 1
    had_icc_profile: bool
    had_alpha: bool
    exif_orientation: int  # 1 = upright already
    low_resolution: bool
    version: str = NORMALISE_VERSION

    @property
    def width(self) -> int:
        return int(self.pixels.shape[1])

    @property
    def height(self) -> int:
        return int(self.pixels.shape[0])


_SRGB = None if ImageCms is None else ImageCms.createProfile("sRGB")

#: Colour-profile conversion where Pillow has no LittleCMS (the browser build, whose Pillow
#: lacks it): `(image, icc_bytes, output_mode) -> image in sRGB`, raising ValueError when the
#: profile cannot be read. wardrobe_lab.browser.codecs installs one that runs LittleCMS
#: compiled to WebAssembly with the same settings as ImageCms.profileToProfile below
#: (perceptual intent, 8-bit RGBA, no flags), so the pixels are the same.
ICC_TO_SRGB: Callable[[Image.Image, bytes, str], Image.Image] | None = None


def resize_area(pixels: NDArray[np.uint8], width: int, height: int) -> NDArray[np.uint8]:
    """Downscale with pixel-area averaging (OpenCV INTER_AREA)."""
    out = cv2.resize(pixels, (width, height), interpolation=cv2.INTER_AREA)
    return np.asarray(out, dtype=np.uint8)


def _to_srgb(img: Image.Image) -> tuple[Image.Image, bool]:
    icc = img.info.get("icc_profile")
    if not icc:
        return img, False
    if ImageCms is None:
        return _to_srgb_external(img, icc), True
    try:
        src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
    except (OSError, ImageCms.PyCMSError) as exc:
        raise ImageRejected(f"embedded colour profile could not be read ({exc})") from exc
    img, mode = _prepare_mode(img)
    converted = ImageCms.profileToProfile(img, src, _SRGB, outputMode=mode)
    assert converted is not None  # profileToProfile returns an image when inPlace is False
    return converted, True


def _prepare_mode(img: Image.Image) -> tuple[Image.Image, str]:
    mode = "RGBA" if "A" in img.getbands() else "RGB"
    if img.mode not in ("RGB", "RGBA"):
        if img.mode == "CMYK":
            mode = "RGB"
        else:
            img = img.convert(mode)
    return img, mode


def _to_srgb_external(img: Image.Image, icc: bytes) -> Image.Image:
    if ICC_TO_SRGB is None:
        raise ImageRejected("embedded colour profile cannot be converted in this build")
    img, mode = _prepare_mode(img)
    try:
        return ICC_TO_SRGB(img, icc, mode)
    except ValueError as exc:
        raise ImageRejected(f"embedded colour profile could not be read ({exc})") from exc


def normalise(data: bytes, long_side: int = 1024) -> Normalised:
    """Normalise the bytes of an uploaded photograph. Raises ImageRejected."""
    try:
        img = Image.open(io.BytesIO(data))
        fmt = img.format or "unknown"
        if fmt not in ACCEPTED_FORMATS:
            raise ImageRejected(f"format {fmt} is not accepted (JPEG, PNG, WebP, HEIC)")
        if img.width * img.height > MAX_PIXELS:
            raise ImageRejected(f"image is larger than {MAX_PIXELS // 1_000_000} megapixels")
        img.load()
    except UnidentifiedImageError as exc:
        raise ImageRejected("not an image file") from exc
    except Image.DecompressionBombError as exc:
        raise ImageRejected("image is too large to open safely") from exc
    except OSError as exc:
        raise ImageRejected(f"image could not be decoded ({exc})") from exc

    orientation = int(img.getexif().get(0x0112, 1) or 1)
    upright = ImageOps.exif_transpose(img)
    upright, had_icc = _to_srgb(upright)

    had_alpha = "A" in upright.getbands() or "transparency" in upright.info
    if had_alpha:
        rgba = upright.convert("RGBA")
        canvas = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        upright = Image.alpha_composite(canvas, rgba)
    rgb = upright.convert("RGB")

    src_w, src_h = rgb.size
    pixels = np.asarray(rgb, dtype=np.uint8)
    scale = min(1.0, long_side / max(src_w, src_h))
    if scale < 1.0:
        pixels = resize_area(pixels, max(1, round(src_w * scale)), max(1, round(src_h * scale)))

    return Normalised(
        pixels=np.ascontiguousarray(pixels),
        source_format=fmt,
        source_width=src_w,
        source_height=src_h,
        scale_factor=scale,
        had_icc_profile=had_icc,
        had_alpha=had_alpha,
        exif_orientation=orientation,
        low_resolution=max(src_w, src_h) < long_side,
    )


def encode_png(pixels: NDArray[np.uint8]) -> bytes:
    """Lossless PNG with no metadata at all."""
    buf = io.BytesIO()
    Image.fromarray(pixels, "RGB").save(buf, format="PNG", optimize=False)
    return buf.getvalue()


def encode_thumbnail(pixels: NDArray[np.uint8], long_side: int = 480) -> bytes:
    """JPEG thumbnail for the archive grid, with no metadata."""
    h, w = pixels.shape[:2]
    scale = min(1.0, long_side / max(w, h))
    if scale < 1.0:
        pixels = resize_area(pixels, max(1, round(w * scale)), max(1, round(h * scale)))
    buf = io.BytesIO()
    Image.fromarray(pixels, "RGB").save(buf, format="JPEG", quality=85)
    return buf.getvalue()
