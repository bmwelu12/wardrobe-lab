"""colour.correction on synthetic colour casts whose true colours are known.

Thresholds, fixed before this test was written (ROADMAP M13): after correction every
neutral patch is within ΔE00 2 of its true value, every coloured patch is closer to its
true value than before, and the median coloured patch is within ΔE00 3.
"""

from __future__ import annotations

import numpy as np
import pytest

from wardrobe_lab.analysis.colour_space import delta_e00, lab_from_srgb
from wardrobe_lab.analysis.correction import (
    CardRefused,
    Rect,
    apply,
    check_card,
    to_linear,
    to_srgb8,
    y_from_l_star,
)

# A 24-patch reference chart (sRGB, D65; the usual published values for the classic chart).
COLOURED = [
    (115, 82, 68), (194, 150, 130), (98, 122, 157), (87, 108, 67), (133, 128, 177),
    (103, 189, 170), (214, 126, 44), (80, 91, 166), (193, 90, 99), (94, 60, 108),
    (157, 188, 64), (224, 163, 46), (56, 61, 150), (70, 148, 73), (175, 54, 60),
    (231, 199, 31), (187, 86, 149), (8, 133, 161),
]  # fmt: skip
NEUTRAL = [(243, 243, 242), (200, 200, 200), (160, 160, 160), (122, 122, 121), (85, 85, 85),
           (52, 52, 52)]  # fmt: skip
CARD = tuple(int(v) for v in to_srgb8(np.full(3, y_from_l_star(50.0))))  # L* 50 grey

# Casts as linear-RGB channel gains (light colour × exposure).
CASTS = {
    "warm tungsten": (1.05, 0.80, 0.50),
    "cool shade": (0.70, 0.80, 0.98),
}
PATCH = 40


def chart(card=CARD):
    """The patches in a row of 40 px squares, and the card as a 120 px square below."""
    colours = COLOURED + NEUTRAL
    img = np.full((PATCH + 160, PATCH * len(colours), 3), 128, np.uint8)
    for k, c in enumerate(colours):
        img[:PATCH, k * PATCH : (k + 1) * PATCH] = c
    img[PATCH + 20 : PATCH + 140, 20:140] = card
    return img, Rect(20, PATCH + 20, 120, 120)


def cast(img, gains):
    return to_srgb8(to_linear(img) * np.asarray(gains))


def patch_means(img):
    n = len(COLOURED) + len(NEUTRAL)
    # The middle of each patch, away from its edges.
    return np.array(
        [img[10 : PATCH - 10, k * PATCH + 10 : (k + 1) * PATCH - 10].reshape(-1, 3).mean(0)
         for k in range(n)]
    )  # fmt: skip


def errors(img):
    true = lab_from_srgb(np.array(COLOURED + NEUTRAL, float))
    return delta_e00(lab_from_srgb(patch_means(img)), true)


def test_card_reference_is_l_star_50() -> None:
    assert lab_from_srgb(np.array(CARD, float))[0] == pytest.approx(50, abs=0.3)
    assert y_from_l_star(50) == pytest.approx(0.1842, abs=1e-4)


@pytest.mark.parametrize("name", list(CASTS))
def test_correction_undoes_a_colour_cast(name: str) -> None:
    img, rect = chart()
    seen = cast(img, CASTS[name])
    before = errors(seen)
    card = check_card(seen, rect)
    fixed, _ = apply(seen, card["gains"])
    after = errors(fixed)
    nc = len(COLOURED)
    assert np.all(after[nc:] <= 2.0), (name, after[nc:])
    assert np.all(after[:nc] < before[:nc]), (name, before[:nc], after[:nc])
    assert np.median(after[:nc]) <= 3.0
    # The card itself lands on neutral L* 50.
    lab = lab_from_srgb(fixed[rect.y + 30 : rect.y + 90, rect.x + 30 : rect.x + 90].reshape(-1, 3))
    assert lab.mean(0) == pytest.approx([50, 0, 0], abs=0.6)


def test_an_uncast_photo_is_left_almost_unchanged() -> None:
    img, rect = chart()
    card = check_card(img, rect)
    assert card["gains"] == pytest.approx([1, 1, 1], abs=0.01)
    fixed, clipped = apply(img, card["gains"])
    assert np.abs(fixed.astype(int) - img.astype(int)).max() <= 2 and clipped == 0


def test_exposure_is_part_of_the_correction() -> None:
    img, rect = chart()
    dark = cast(img, (0.5, 0.5, 0.5))
    card = check_card(dark, rect)
    assert card["exposure"] == pytest.approx(2.0, rel=0.02)
    assert card["white_balance"] == pytest.approx([1, 1, 1], abs=0.01)


def test_deterministic() -> None:
    img, rect = chart()
    seen = cast(img, CASTS["warm tungsten"])
    a, b = check_card(seen, rect), check_card(seen, rect)
    assert a == b
    assert np.array_equal(apply(seen, a["gains"])[0], apply(seen, b["gains"])[0])


def test_clipped_card_is_refused() -> None:
    img, rect = chart(card=(252, 250, 251))
    with pytest.raises(CardRefused, match="clipped"):
        check_card(img, rect)
    img, rect = chart(card=(3, 3, 3))
    with pytest.raises(CardRefused, match="clipped"):
        check_card(img, rect)


def test_uneven_card_is_refused() -> None:
    img, rect = chart()
    # A light fall-off of 20 % from left to right across the card.
    ramp = np.linspace(1.0, 0.8, rect.w)[None, :, None]
    region = img[rect.y : rect.y + rect.h, rect.x : rect.x + rect.w]
    img[rect.y : rect.y + rect.h, rect.x : rect.x + rect.w] = to_srgb8(to_linear(region) * ramp)
    with pytest.raises(CardRefused, match="uneven"):
        check_card(img, rect)


def test_card_with_something_else_inside_is_refused() -> None:
    img, rect = chart()
    img[rect.y + 30 : rect.y + 90 : 4, rect.x + 30 : rect.x + 90] = (20, 20, 20)  # stripes
    with pytest.raises(CardRefused, match="not uniform"):
        check_card(img, rect)


def test_tiny_or_dark_card_is_refused() -> None:
    img, _ = chart()
    with pytest.raises(CardRefused, match="too small"):
        check_card(img, Rect(20, PATCH + 20, 18, 18))
    img, rect = chart(card=(30, 30, 30))
    with pytest.raises(CardRefused, match="too dark"):
        check_card(img, rect)


def test_rectangle_outside_the_image_is_clipped_to_it() -> None:
    img, _ = chart()
    with pytest.raises(CardRefused, match="too small"):
        check_card(img, Rect(img.shape[1] - 5, 0, 100, 100))


def test_clipping_by_the_correction_is_reported() -> None:
    img, rect = chart()
    dim = cast(img, (0.4, 0.4, 0.4))  # card at about L* 31; white patch becomes very bright
    card = check_card(dim, rect)
    _, clipped = apply(dim, card["gains"])
    assert clipped == 0.0
    bright = img.copy()
    bright[:PATCH, : PATCH * 3] = 255
    _, clipped = apply(bright, [1.5, 1.5, 1.5])
    assert clipped > 0
