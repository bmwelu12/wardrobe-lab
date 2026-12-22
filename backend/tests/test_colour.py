"""colour.kmeans_lab on synthetic images whose colours and proportions are known."""

import json

import cv2
import numpy as np
import pytest

from tests.fixtures.scenes import H, W, coat_mask, compose, leopard, scarf_mask, zebra
from wardrobe_lab.analysis.base import REGISTRY, ItemContext, resolve_params
from wardrobe_lab.analysis.colour import KMEANS_LAB, OUTSIDE
from wardrobe_lab.analysis.colour_space import delta_e00, lab_from_srgb, srgb_from_hex


def run(pixels: np.ndarray, mask: np.ndarray, **overrides: object):
    return KMEANS_LAB.run(ItemContext(pixels, mask), resolve_params(KMEANS_LAB, overrides))


def eroded(mask: np.ndarray, px: int = 3) -> np.ndarray:
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * px + 1, 2 * px + 1))
    return cv2.erode(mask, k).astype(bool)


def de(hex_code: str, rgb: tuple[int, int, int]) -> float:
    a = lab_from_srgb(np.array(srgb_from_hex(hex_code)))
    return float(delta_e00(a, lab_from_srgb(np.array(rgb))))


def three_bands(shares=(0.5, 0.3, 0.2), noise: float = 2.0):
    colours = [(196, 154, 108), (40, 28, 22), (240, 234, 222)]
    img = np.full((H, W, 3), (120, 160, 200), np.uint8)  # backdrop, never measured
    mask = np.zeros((H, W), np.uint8)
    top, bottom, left, right = 112, 912, 184, 584
    mask[top:bottom, left:right] = 1
    y = top
    for c, s in zip(colours, shares, strict=True):
        h = round((bottom - top) * s)
        img[y : y + h, left:right] = c
        y += h
    rng = np.random.default_rng(1)
    img = np.clip(img + rng.normal(0, noise, img.shape), 0, 255).astype(np.uint8)
    return img, mask, colours


def test_registered() -> None:
    assert REGISTRY["colour.kmeans_lab"] is KMEANS_LAB


def test_three_flat_colours_recovered_with_their_proportions() -> None:
    img, mask, colours = three_bands()
    r = run(img, mask)
    assert r.status == "ok" and r.values is not None
    clusters = r.values["clusters"]
    assert r.values["k"] == 3 and r.values["k_method"] == "silhouette"
    for cl, colour, share in zip(clusters, colours, (0.5, 0.3, 0.2), strict=True):
        assert de(cl["hex"], colour) < 2  # R3.1
        assert cl["share"] == pytest.approx(share, abs=0.01)
    assert sum(c["share"] for c in clusters) == pytest.approx(1.0, abs=1e-9)
    assert [c["role"] for c in clusters] == ["ground", "print", "print"]
    assert set(r.values["silhouette"]) == {str(k) for k in range(2, 9)}


def test_backdrop_outside_the_mask_never_counts() -> None:
    img, mask, _ = three_bands()
    r = run(img, mask)
    assert r.values is not None
    assert all(de(c["hex"], (120, 160, 200)) > 10 for c in r.values["clusters"])


def test_owner_k_is_used_and_recorded() -> None:
    img, mask, _ = three_bands()
    r = run(img, mask, k=2)
    assert r.values is not None
    assert r.values["k_method"] == "owner" and r.values["k_fitted"] == 2
    assert r.values["silhouette"] == {}


def test_near_identical_colours_are_merged_and_the_merge_recorded() -> None:
    # Two camels about ΔE00 1.5 apart, plus black: forced k = 3 must come back as 2.
    img = np.zeros((H, W, 3), np.uint8)
    mask = np.zeros((H, W), np.uint8)
    mask[100:900, 200:600] = 1
    img[100:400, 200:600] = (196, 154, 108)
    img[400:700, 200:600] = (198, 152, 104)
    img[700:900, 200:600] = (20, 18, 16)
    assert de("#C49A6C", (198, 152, 104)) < 3
    r = run(img, mask, k=3)
    assert r.values is not None
    assert r.values["k_fitted"] == 3 and r.values["k"] == 2
    assert len(r.values["merges"]) == 1
    assert r.values["merges"][0]["delta_e00"] < 3


def test_zebra_two_colours_in_measured_proportions() -> None:
    pattern, truth = zebra(), scarf_mask()
    r = run(compose(pattern, truth, seed=3), truth)
    assert r.values is not None
    inside = eroded(truth)
    white = np.all(pattern == (240, 236, 228), axis=2)
    expected_white = white[inside].mean()
    clusters = {c["name"]: c for c in r.values["clusters"]}
    assert r.values["k"] == 2
    light = max(r.values["clusters"], key=lambda c: c["lab"][0])
    dark = min(r.values["clusters"], key=lambda c: c["lab"][0])
    assert de(light["hex"], (240, 236, 228)) < 2 and de(dark["hex"], (18, 16, 15)) < 2
    assert light["share"] == pytest.approx(expected_white, abs=0.01)
    assert clusters  # names assigned


def test_leopard_ground_and_spot_colours() -> None:
    pattern, truth = leopard(5), coat_mask()
    r = run(compose(pattern, truth, seed=4), truth)
    assert r.values is not None
    inside = eroded(truth)
    ground_share = np.all(pattern == (196, 154, 108), axis=2)[inside].mean()
    ground = r.values["clusters"][0]
    assert ground["role"] == "ground"
    assert de(ground["hex"], (196, 154, 108)) < 2
    assert ground["share"] == pytest.approx(ground_share, abs=0.01)
    for colour in [(28, 20, 16), (120, 80, 48)]:
        assert min(de(c["hex"], colour) for c in r.values["clusters"]) < 3


def test_uniform_item_is_one_colour() -> None:
    img = np.full((H, W, 3), (107, 30, 36), np.uint8)
    mask = np.zeros((H, W), np.uint8)
    mask[200:800, 200:600] = 1
    r = run(img, mask)
    assert r.values is not None
    assert r.values["k"] == 1 and r.values["k_method"] == "uniform"
    assert r.values["clusters"][0]["hex"] == "#6B1E24"
    assert r.values["clusters"][0]["share"] == 1.0


def test_pure_colour_gets_its_css_name_at_zero_distance() -> None:
    img = np.full((H, W, 3), (255, 0, 0), np.uint8)
    mask = np.zeros((H, W), np.uint8)
    mask[200:800, 200:600] = 1
    r = run(img, mask)
    assert r.values is not None
    c = r.values["clusters"][0]
    assert (c["name"], c["name_delta_e00"]) == ("red", 0.0)


def test_too_few_pixels_fails_with_a_reason() -> None:
    img = np.zeros((H, W, 3), np.uint8)
    mask = np.zeros((H, W), np.uint8)
    mask[10:30, 10:30] = 1
    r = run(img, mask)
    assert r.status == "failed" and r.values is None
    assert "too few item pixels" in (r.failure_reason or "")


def test_same_input_same_output_byte_for_byte() -> None:
    pattern, truth = leopard(9), coat_mask()
    img = compose(pattern, truth, seed=2)
    a, b = run(img, truth), run(img, truth)
    assert json.dumps(a.values, sort_keys=True) == json.dumps(b.values, sort_keys=True)
    np.testing.assert_array_equal(a.artefacts["labels"], b.artefacts["labels"])


def test_histogram_samples_and_label_map() -> None:
    img, mask, _ = three_bands()
    r = run(img, mask)
    assert r.values is not None
    hist = r.values["histogram"]
    assert sum(v for _, v in hist["nonzero"]) == pytest.approx(1.0, abs=1e-4)
    assert all(0 <= i < 512 for i, _ in hist["nonzero"])
    rows = r.values["samples"]["rows"]
    assert len(rows) == 600
    inside = eroded(mask)
    assert all(inside[y, x] and 0 <= c < 3 for x, y, c, *_ in rows)
    labels = r.artefacts["labels"]
    assert max(labels.shape) == 160
    assert set(np.unique(labels)) == {0, 1, 2, OUTSIDE}


def test_unknown_parameter_is_rejected() -> None:
    with pytest.raises(ValueError, match="unknown parameters"):
        resolve_params(KMEANS_LAB, {"clusters": 4})


def test_one_noisy_black_is_one_colour_not_two() -> None:
    # Near black, sensor noise spreads widely in CIELAB; K-means cuts it in two clusters
    # about ΔE00 6 apart. There is no gap between them, so they merge.
    img = compose(np.full((H, W, 3), 20, np.uint8), scarf_mask(), shadow=False, seed=5)
    r = run(img, scarf_mask())
    assert r.values is not None
    assert r.values["k"] == 1
    assert [m["reason"] for m in r.values["merges"]] == ["no_gap"]


def test_two_close_colours_with_a_gap_stay_apart() -> None:
    # Two blacks about ΔE00 5 apart with little noise: a real difference, kept.
    img = np.zeros((H, W, 3), np.uint8)
    mask = np.zeros((H, W), np.uint8)
    mask[100:900, 200:600] = 1
    img[100:500, 200:600] = (20, 20, 20)
    img[500:900, 200:600] = (36, 30, 26)
    rng = np.random.default_rng(3)
    img = np.clip(img + rng.normal(0, 0.6, img.shape), 0, 255).astype(np.uint8)
    assert de("#141414", (36, 30, 26)) > 4
    r = run(img, mask)
    assert r.values is not None
    assert r.values["k"] == 2 and r.values["merges"] == []


def test_gap_ratio() -> None:
    from wardrobe_lab.analysis.colour import gap_ratio

    rng = np.random.default_rng(0)
    one = rng.normal(0, 1, (4000, 3))
    left, right = one[one[:, 0] < 0], one[one[:, 0] >= 0]
    assert gap_ratio(left, right) > 1  # a single blob cut in half
    far = rng.normal(0, 1, (2000, 3)) + np.array([12, 0, 0])
    apart = gap_ratio(rng.normal(0, 1, (2000, 3)), far)
    assert apart < 0.05


def soft_two_tone() -> tuple[np.ndarray, np.ndarray]:
    """Dark rosettes on a tan ground, one hue, edges blurred so tones run into each other
    with no density gap between them (a fur print as a phone photographs it)."""
    rng = np.random.default_rng(11)
    img = np.zeros((H, W, 3), np.uint8)
    img[:] = (146, 121, 91)  # tan ground
    for _ in range(260):
        y, x = int(rng.integers(0, H)), int(rng.integers(0, W))
        cv2.circle(img, (x, y), int(rng.integers(6, 16)), (35, 27, 21), -1)
    img = cv2.GaussianBlur(img, (0, 0), 6)
    img = np.clip(img + rng.normal(0, 3, img.shape), 0, 255).astype(np.uint8)
    mask = np.zeros((H, W), np.uint8)
    mask[100:900, 150:650] = 1
    return img, mask


def test_owner_k_is_not_undone_by_the_no_gap_merge() -> None:
    img, mask = soft_two_tone()
    auto = run(img, mask)
    assert auto.values is not None
    # Colour alone shows no gap: the automatic method calls it one colour, recorded.
    assert auto.values["k"] == 1
    assert [m["reason"] for m in auto.values["merges"]] == ["no_gap"]
    owner = run(img, mask, k=2)
    assert owner.values is not None
    assert owner.values["k_method"] == "owner" and owner.values["k"] == 2
    assert owner.values["merges"] == []
    ground, spots = (c["hex"] for c in owner.values["clusters"])
    assert de(ground, (146, 121, 91)) < 5  # the ground, recovered
    # The spot cluster takes in the blurred edge tones too, so it is lighter than the
    # pure spot colour, but far darker than the ground.
    assert de(spots, (35, 27, 21)) < 15 and de(spots, (146, 121, 91)) > 20


def test_owner_k_still_merges_identical_colours() -> None:
    img, mask, _ = three_bands()
    r = run(img, mask, k=6)
    assert r.values is not None
    # Clusters under ΔE00 3 apart still merge; the no-gap test is not applied.
    assert 3 <= r.values["k"] < 6
    assert r.values["merges"] and {m["reason"] for m in r.values["merges"]} == {"close"}
