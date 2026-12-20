"""Experiment 001 metrics on inputs small enough to compute by hand."""

from datetime import date

import numpy as np
import pytest

from wardrobe_lab.experiments.e001_obsession import metrics as m


def test_hhi_and_effective_colours() -> None:
    assert m.hhi([0.5, 0.5]) == pytest.approx((0.5, 2.0))
    # 0.7² + 0.2² + 0.1² = 0.49 + 0.04 + 0.01 = 0.54; 1 / 0.54 = 1.8519
    h, eff = m.hhi([0.7, 0.2, 0.1])
    assert h == pytest.approx(0.54) and eff == pytest.approx(1 / 0.54)
    # Shares are normalised first: counts work too.
    assert m.hhi([7, 2, 1]) == pytest.approx((0.54, 1 / 0.54))
    with pytest.raises(ValueError):
        m.hhi([])


def test_shannon_diversity() -> None:
    assert m.shannon({"leopard": 2, "zebra": 2}) == pytest.approx(np.log(2))
    # −(¾ ln ¾ + ¼ ln ¼) = 0.215762 + 0.346574 = 0.562335
    assert m.shannon({"leopard": 3, "zebra": 1, "snake": 0}) == pytest.approx(0.562335, abs=1e-6)
    assert m.shannon({"leopard": 5}) == 0


def test_median_pairwise_delta_e00_of_greys() -> None:
    # Greys differ only in L*: ΔE00 = ΔL / S_L, with L̄ = 55:
    # S_L = 1 + 0.015·25 / √(20 + 25) = 1.055902, so ΔE00 = 10 / 1.055902 = 9.4706.
    greys = [(50, 0, 0), (60, 0, 0), (50, 0, 0)]
    assert m.pairwise_delta_e00(greys) == pytest.approx([9.4706, 0.0, 9.4706], abs=1e-4)
    assert m.median_pairwise_delta_e00(greys) == pytest.approx(9.4706, abs=1e-4)
    with pytest.raises(ValueError):
        m.median_pairwise_delta_e00([(50, 0, 0)])


def test_collection_palette_weights_each_item_equally() -> None:
    black, camel, ivory = (20.0, 0.0, 0.0), (60.0, 10.0, 30.0), (92.0, 0.0, 8.0)

    def j(c: tuple[float, float, float], d: float) -> tuple[float, float, float]:
        return (c[0] + d, c[1], c[2])

    palettes = [
        [(black, 0.5), (camel, 0.5)],
        [(j(camel, 1), 1.0)],
        [(j(black, 1), 0.25), (ivory, 0.75)],
        [(j(camel, -1), 0.5), (j(ivory, 1), 0.5)],
    ]
    out = m.collection_palette(palettes)
    assert out["k"] == 3
    # camel (0.5 + 1 + 0.5) / 4 = 0.5; ivory (0.75 + 0.5) / 4 = 0.3125; black 0.75 / 4
    assert [c["share"] for c in out["clusters"]] == pytest.approx([0.5, 0.3125, 0.1875])
    # weighted centre of camel: L* = (60·⅛ + 61·¼ + 59·⅛) ÷ ½ = 60.25
    assert out["clusters"][0]["lab"] == pytest.approx([60.25, 10.0, 30.0])
    assert out["clusters"][0]["items"] == [0, 1, 3]
    assert out["silhouette"]["3"] == max(out["silhouette"].values())
    # Deterministic: same inputs, same answer.
    assert m.collection_palette(palettes) == out


def test_collection_palette_with_two_distinct_colours() -> None:
    grey, white = (50.0, 0.0, 0.0), (80.0, 0.0, 0.0)
    out = m.collection_palette([[(grey, 1.0)], [(grey, 1.0)], [(white, 0.5), (grey, 0.5)]])
    # grey 1/3 + 1/3 + 1/6 = 5/6, white 1/6; H = 25/36 + 1/36 = 26/36
    assert out["k"] == 2
    assert [c["share"] for c in out["clusters"]] == pytest.approx([5 / 6, 1 / 6])
    assert m.hhi([c["share"] for c in out["clusters"]])[0] == pytest.approx(26 / 36)


def test_nearest_redundancy_and_curve() -> None:
    s = np.array([[1, 0.9, 0.2], [0.9, 1, 0.3], [0.2, 0.3, 1]])
    nn, idx = m.nearest(s)
    assert nn.tolist() == [0.9, 0.9, 0.3] and idx.tolist() == [1, 0, 1]
    assert m.redundancy_rate(nn, 0.85) == pytest.approx(2 / 3)
    assert m.redundancy_rate(nn, 0.9) == pytest.approx(2 / 3)  # "at or above"
    curve = m.redundancy_curve(nn, [0.2, 0.5, 0.95])
    assert [t for t, _ in curve] == [0.2, 0.5, 0.95]
    assert [r for _, r in curve] == pytest.approx([1.0, 2 / 3, 0.0])


def test_combine_matches_similarity_v1() -> None:
    dp = np.array([[0, 1, 2], [1, 0, 2], [2, 2, 0]], float)
    dt = np.array([[0, 4, 2], [4, 0, 4], [2, 4, 0]], float)
    s = m.combine(dp, dt, {"palette": 0.6, "texture": 0.4})
    # S01 = 1 − (0.6·½ + 0.4·1) = 0.3; S02 = 1 − (0.6·1 + 0.4·½) = 0.2; S12 = 0
    assert s[0, 1] == pytest.approx(0.3) and s[0, 2] == pytest.approx(0.2)
    assert s[1, 2] == pytest.approx(0.0) and np.allclose(np.diag(s), 1)


def test_spearman_with_ties() -> None:
    assert m.spearman([1, 2, 3, 4, 5], [2, 4, 6, 8, 10]) == pytest.approx(1)
    assert m.spearman([1, 2, 3, 4, 5], [9, 7, 5, 3, 1]) == pytest.approx(-1)
    # ranks x 1..4, y 1.5 1.5 3.5 3.5 → Σab = 4, |a|² = 5, |b|² = 4: ρ = 4 / √20
    assert m.spearman([1, 2, 3, 4], [1, 1, 2, 2]) == pytest.approx(4 / np.sqrt(20))


def test_permutation_test() -> None:
    x = list(range(10))
    perfect = m.permutation_test(x, [v * 2.0 for v in x], permutations=10_000, seed=42)
    assert perfect["rho"] == pytest.approx(1)
    # Only the identity and the reversal reach |ρ| = 1 (2 in 10! orders): p ≈ 1/10,001.
    assert perfect["p"] <= 3 / 10_001
    noise = np.random.default_rng(0).random(10)
    a = m.permutation_test(x, noise.tolist(), permutations=2_000, seed=42)
    b = m.permutation_test(x, noise.tolist(), permutations=2_000, seed=42)
    assert a["p"] == b["p"] and a["rho"] == pytest.approx(m.spearman(x, noise.tolist()))
    assert len(a["null"]) == 2_000 and abs(float(np.mean(a["null"]))) < 0.05


def test_percentile_is_mid_rank() -> None:
    assert m.percentile([1, 2, 3, 4], 2.5) == 50
    assert m.percentile([1, 2, 3, 4], 2) == pytest.approx(37.5)  # (1 + ½) / 4
    assert m.percentile([1, 2, 3, 4], 0) == 0 and m.percentile([1, 2, 3, 4], 9) == 100


def test_wear_rate() -> None:
    # 365 days ÷ 30.4375 = 11.991786 months; 10 ÷ 11.991786 = 0.833904
    assert m.wear_rate(10, date(2026, 1, 1), date(2027, 1, 1)) == pytest.approx(0.833904, abs=1e-6)
    assert m.wear_rate(3, date(2027, 1, 1), date(2027, 1, 1)) is None


def test_null_references_are_seeded_and_bounded() -> None:
    def rng() -> np.random.Generator:
        return np.random.default_rng(42)

    conc = m.null_concentration(3, 500, rng())
    assert conc.min() >= 1 / 3 - 1e-9 and conc.max() <= 1
    assert np.array_equal(conc, m.null_concentration(3, 500, rng()))
    # One family to choose from: every draw has diversity 0.
    assert np.all(m.null_family_diversity(6, 1, 50, rng()) == 0)
    fam = m.null_family_diversity(9, 9, 500, rng())
    assert 0 < fam.mean() < np.log(9)
    # A pool of one colour: every ground identical, spread 0.
    assert np.all(m.null_ground_spread([(50, 0, 0)], 4, 20, rng()) == 0)
    # Re-pairing textures cannot create duplicates when no two palettes are close.
    dp = np.array([[0, 5, 5], [5, 0, 5], [5, 5, 0]], float)
    dt = np.array([[0, 1, 2], [1, 0, 3], [2, 3, 0]], float)
    red = m.null_redundancy(dp, dt, {"palette": 0.6, "texture": 0.4}, 0.9, 50, rng())
    assert np.all(red == 0)
