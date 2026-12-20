from pathlib import Path

import numpy as np
import pytest

from wardrobe_lab.analysis.colour_names import NAMED_COLOURS
from wardrobe_lab.analysis.colour_space import (
    delta_e00,
    hex_from_srgb,
    lab_from_srgb,
    srgb_from_hex,
    srgb_from_lab,
)

SHARMA = Path(__file__).parent / "fixtures" / "sharma_ciede2000.tsv"


def _sharma() -> np.ndarray:
    rows = [
        line.split("\t")
        for line in SHARMA.read_text().splitlines()
        if line and not line.startswith(("#", "pair"))
    ]
    return np.array(rows, dtype=np.float64)


def test_ciede2000_matches_all_34_sharma_pairs() -> None:
    data = _sharma()
    assert data.shape == (34, 8)
    got = delta_e00(data[:, 1:4], data[:, 4:7])
    np.testing.assert_allclose(got, data[:, 7], atol=1e-4)


def test_ciede2000_is_symmetric_and_zero_on_identity() -> None:
    data = _sharma()
    np.testing.assert_allclose(delta_e00(data[:, 4:7], data[:, 1:4]), data[:, 7], atol=1e-4)
    np.testing.assert_allclose(delta_e00(data[:, 1:4], data[:, 1:4]), 0.0, atol=1e-12)


@pytest.mark.parametrize(
    ("rgb", "lab"),
    [
        ((255, 255, 255), (100.0, 0.0, 0.0)),
        ((0, 0, 0), (0.0, 0.0, 0.0)),
        ((255, 0, 0), (53.2408, 80.0925, 67.2032)),
        ((0, 255, 0), (87.7347, -86.1827, 83.1793)),
        ((0, 0, 255), (32.2970, 79.1875, -107.8602)),
    ],
)
def test_srgb_to_lab_reference_values(rgb: tuple[int, int, int], lab: tuple[float, ...]) -> None:
    np.testing.assert_allclose(lab_from_srgb(np.array(rgb)), lab, atol=2e-3)


def test_greys_are_neutral_and_lightness_rises() -> None:
    greys = np.repeat(np.arange(256)[:, None], 3, axis=1)
    lab = lab_from_srgb(greys)
    np.testing.assert_allclose(lab[:, 1:], 0.0, atol=1e-4)
    assert np.all(np.diff(lab[:, 0]) > 0)


def test_lab_round_trip_is_exact_on_8_bit_values() -> None:
    rng = np.random.default_rng(0)
    rgb = rng.integers(0, 256, size=(2000, 3))
    back, oog = srgb_from_lab(lab_from_srgb(rgb))
    np.testing.assert_array_equal(back, rgb)
    assert not oog.any()


def test_out_of_gamut_lab_is_flagged_and_clipped() -> None:
    rgb, oog = srgb_from_lab(np.array([50.0, 120.0, 0.0]))
    assert bool(oog)
    assert rgb.min() >= 0 and rgb.max() <= 255


def test_hex_helpers() -> None:
    assert hex_from_srgb((196, 154, 108)) == "#C49A6C"
    assert srgb_from_hex("#c49a6c") == (196, 154, 108)


def test_colour_name_table_is_unique_and_sorted() -> None:
    names = [n for n, _ in NAMED_COLOURS]
    hexes = [h for _, h in NAMED_COLOURS]
    assert names == sorted(names)
    assert len(set(names)) == len(names) == 139
    assert len(set(hexes)) == len(hexes)
    assert all("gray" not in n for n in names)
