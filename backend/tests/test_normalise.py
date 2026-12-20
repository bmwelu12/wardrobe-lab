import io

import numpy as np
import pytest
from PIL import Image

from tests.fixtures import images
from wardrobe_lab.analysis.normalise import (
    NORMALISE_VERSION,
    ImageRejected,
    encode_png,
    encode_thumbnail,
    normalise,
)


def colour_at(pixels: np.ndarray, fx: float, fy: float) -> tuple[int, int, int]:
    h, w = pixels.shape[:2]
    r, g, b = pixels[int(fy * h), int(fx * w)]
    return int(r), int(g), int(b)


def nearest_name(rgb: tuple[int, int, int]) -> str:
    refs = {
        "red": (220, 30, 30),
        "green": (30, 200, 60),
        "blue": (30, 60, 220),
        "white": (250,) * 3,
    }
    return min(refs, key=lambda k: sum((a - b) ** 2 for a, b in zip(refs[k], rgb, strict=True)))


def test_upright_image_is_unchanged_in_layout() -> None:
    n = normalise(images.jpeg_bytes(images.quadrants()))
    assert (n.width, n.height) == (400, 300)
    assert n.exif_orientation == 1
    assert nearest_name(colour_at(n.pixels, 0.25, 0.25)) == "red"
    assert nearest_name(colour_at(n.pixels, 0.75, 0.75)) == "white"


def test_exif_orientation_6_is_rotated_upright() -> None:
    # Orientation 6: the stored image must be rotated 90° clockwise to display.
    n = normalise(images.jpeg_bytes(images.quadrants(), orientation=6))
    assert n.exif_orientation == 6
    assert (n.width, n.height) == (300, 400)
    # After a 90° clockwise turn, the stored bottom-left (blue) is top-left.
    assert nearest_name(colour_at(n.pixels, 0.25, 0.25)) == "blue"
    assert nearest_name(colour_at(n.pixels, 0.75, 0.25)) == "red"


def test_large_image_is_downscaled_to_long_side() -> None:
    n = normalise(images.jpeg_bytes(images.quadrants(4000, 3000)), long_side=1024)
    assert (n.width, n.height) == (1024, 768)
    assert n.scale_factor == pytest.approx(1024 / 4000)
    assert not n.low_resolution


def test_small_image_is_never_upscaled_and_is_flagged() -> None:
    n = normalise(images.jpeg_bytes(images.quadrants(400, 300)), long_side=1024)
    assert (n.width, n.height) == (400, 300)
    assert n.scale_factor == 1.0
    assert n.low_resolution


def test_transparency_is_composited_on_white() -> None:
    n = normalise(images.png_bytes(images.transparent_square()))
    assert n.had_alpha
    assert colour_at(n.pixels, 0.05, 0.05) == (255, 255, 255)
    assert colour_at(n.pixels, 0.5, 0.5) == (0, 0, 0)


def test_srgb_profile_is_honoured_without_shifting_colours() -> None:
    src = images.quadrants()
    n = normalise(images.png_bytes(src, icc=images.srgb_icc()))
    assert n.had_icc_profile
    diff = np.abs(n.pixels.astype(int) - np.asarray(src, dtype=int))
    assert diff.max() <= 2  # sRGB → sRGB is (near) identity


def test_normalisation_is_deterministic() -> None:
    data = images.jpeg_bytes(images.quadrants(3000, 2000), orientation=8)
    a, b = normalise(data), normalise(data)
    assert np.array_equal(a.pixels, b.pixels)
    assert encode_png(a.pixels) == encode_png(b.pixels)
    assert a.version == NORMALISE_VERSION


@pytest.mark.parametrize("encoder", [encode_png, encode_thumbnail])
def test_derived_files_carry_no_metadata(encoder) -> None:  # type: ignore[no-untyped-def]
    n = normalise(images.jpeg_bytes(images.quadrants(), orientation=6, gps=True))
    out = Image.open(io.BytesIO(encoder(n.pixels)))
    assert len(out.getexif()) == 0
    assert "icc_profile" not in out.info
    assert "exif" not in out.info


def test_thumbnail_long_side() -> None:
    n = normalise(images.jpeg_bytes(images.quadrants(2000, 1000)))
    thumb = Image.open(io.BytesIO(encode_thumbnail(n.pixels, long_side=480)))
    assert thumb.size == (480, 240)


@pytest.mark.parametrize(
    ("data", "reason"),
    [
        (b"definitely not an image", "not an image"),
        (images.gif_bytes(), "format GIF is not accepted"),
    ],
)
def test_rejections_say_why(data: bytes, reason: str) -> None:
    with pytest.raises(ImageRejected, match=reason):
        normalise(data)
