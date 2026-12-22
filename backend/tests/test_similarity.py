"""similarity v1: palette EMD, texture distance, ordering, map and thresholds, on inputs
with known answers."""

import numpy as np
import pytest

from wardrobe_lab.analysis.colour_space import delta_e00
from wardrobe_lab.services import similarity as sim

RED = (50.0, 70.0, 50.0)
BLUE = (30.0, 20.0, -60.0)
GREY = (50.0, 0.0, 0.0)
CREAM = (92.0, 2.0, 12.0)


def tex(**kw: float) -> dict[str, float]:
    base = dict.fromkeys(sim.TEXTURE_KEYS, 0.0)
    base.update(kw)
    return base


def spec(item_id: int, palette, **kw: float) -> sim.Specimen:
    return sim.Specimen(
        item_id, item_id * 10, item_id * 10 + 1, item_id * 10 + 2, palette, tex(**kw)
    )


def test_emd_of_identical_palettes_is_zero() -> None:
    p = ((RED, 0.7), (BLUE, 0.3))
    d, flow, _ = sim.palette_emd(p, p)
    assert d == pytest.approx(0, abs=1e-4)
    assert np.allclose(flow, np.diag([0.7, 0.3]), atol=1e-5)


def test_emd_of_single_colours_is_their_delta_e() -> None:
    d, _, _ = sim.palette_emd(((RED, 1.0),), ((BLUE, 1.0),))
    assert d == pytest.approx(float(delta_e00(np.array(RED), np.array(BLUE))), rel=1e-4)


def test_emd_moves_only_the_mass_that_differs() -> None:
    # Half of a moves nowhere, the other half moves from BLUE to RED.
    d, flow, _ = sim.palette_emd(((RED, 0.5), (BLUE, 0.5)), ((RED, 1.0),))
    expected = 0.5 * float(delta_e00(np.array(BLUE), np.array(RED)))
    assert d == pytest.approx(expected, rel=1e-4)
    assert flow.sum() == pytest.approx(1.0, abs=1e-5)


def test_emd_is_symmetric_and_renormalises_shares() -> None:
    a = ((RED, 0.6), (GREY, 0.4))
    b = ((BLUE, 0.2), (CREAM, 0.6), (GREY, 0.199))
    assert sim.palette_emd(a, b)[0] == pytest.approx(sim.palette_emd(b, a)[0], rel=1e-4)


def test_shared_colours_respect_the_limit() -> None:
    near_red = (51.0, 69.0, 51.0)
    _, flow, cost = sim.palette_emd(((RED, 0.5), (BLUE, 0.5)), ((near_red, 0.5), (CREAM, 0.5)))
    shared = sim.shared_colours(flow, cost)
    assert [(s["a"], s["b"]) for s in shared] == [(0, 0)]
    assert shared[0]["mass"] == pytest.approx(0.5, abs=1e-5) and shared[0]["delta_e00"] < 2


def test_compute_basic_properties() -> None:
    specimens = [
        spec(1, ((RED, 1.0),), edge_density=0.1),
        spec(2, ((RED, 0.9), (GREY, 0.1)), edge_density=0.11),
        spec(3, ((BLUE, 1.0),), edge_density=0.5),
        spec(4, ((CREAM, 1.0),), edge_density=0.0),
    ]
    out = sim.compute(specimens, sim.DEFAULT_WEIGHTS)
    s = np.array(out["similarity"])
    assert np.allclose(np.diag(s), 1) and np.allclose(s, s.T)
    assert s.min() >= 0 and s.max() <= 1
    # 1 and 2 nearly match in palette and texture.
    assert sim.neighbours(out, 1, 1) == [1]
    assert out["item_ids"] == [1, 2, 3, 4]
    assert out["inputs"][0] == {"item": 1, "colour": 10, "print": 11, "texture": 12}
    assert out["scaler"]["edge_density"]["mean"] == pytest.approx(0.1775)


def test_weights_act_as_the_formula_says() -> None:
    specimens = [
        spec(1, ((RED, 1.0),), entropy_bits=1.0),
        spec(2, ((RED, 1.0),), entropy_bits=3.0),  # same palette, different texture
        spec(3, ((BLUE, 1.0),), entropy_bits=1.0),  # same texture, different palette
    ]
    palette_only = sim.compute(specimens, {"palette": 1, "texture": 0})
    texture_only = sim.compute(specimens, {"palette": 0, "texture": 1})
    assert palette_only["similarity"][0][1] == pytest.approx(1.0)
    assert palette_only["similarity"][0][2] == pytest.approx(0.0)
    assert texture_only["similarity"][0][2] == pytest.approx(1.0)
    assert texture_only["similarity"][0][1] == pytest.approx(0.0)
    mixed = sim.compute(specimens, {"palette": 3, "texture": 1})
    pd = np.array(mixed["palette_distance"]) / mixed["norms"]["palette_max"]
    td = np.array(mixed["texture_distance"]) / mixed["norms"]["texture_max"]
    expected = 1 - (3 * pd + td) / 4
    np.fill_diagonal(expected, 1)
    assert np.allclose(mixed["similarity"], expected, atol=1e-3)
    assert sim.neighbours(palette_only, 1, 1) == [1]
    assert sim.neighbours(texture_only, 1, 1) == [2]


def test_needs_three_specimens_and_valid_weights() -> None:
    with pytest.raises(ValueError, match="at least 3"):
        sim.compute([spec(1, ((RED, 1.0),)), spec(2, ((BLUE, 1.0),))], sim.DEFAULT_WEIGHTS)
    with pytest.raises(ValueError):
        sim.parse_weights({"palette": 0, "texture": 0})
    with pytest.raises(ValueError):
        sim.parse_weights({"colour": 1})
    with pytest.raises(ValueError):
        sim.parse_weights({"palette": -1})
    assert sim.parse_weights(None) == {"palette": 0.6, "texture": 0.4}


def test_fingerprint_changes_with_inputs_and_weights() -> None:
    a = [spec(1, ((RED, 1.0),)), spec(2, ((BLUE, 1.0),))]
    fp = sim.fingerprint(a, sim.DEFAULT_WEIGHTS)
    assert fp == sim.fingerprint(list(reversed(a)), sim.DEFAULT_WEIGHTS)
    assert fp != sim.fingerprint(a, {"palette": 0.5, "texture": 0.5})
    b = [a[0], sim.Specimen(2, 99, 21, 22, ((BLUE, 1.0),), tex())]
    assert fp != sim.fingerprint(b, sim.DEFAULT_WEIGHTS)


def test_clustered_order_keeps_groups_together() -> None:
    # Two groups of near-identical palettes, interleaved by id.
    specimens = [
        spec(1, ((RED, 1.0),)),
        spec(2, ((BLUE, 1.0),)),
        spec(3, ((RED, 0.95), (GREY, 0.05))),
        spec(4, ((BLUE, 0.95), (GREY, 0.05))),
        spec(5, ((RED, 0.9), (GREY, 0.1))),
    ]
    out = sim.compute(specimens, {"palette": 1, "texture": 0})
    ids = [out["item_ids"][i] for i in out["order"]]
    groups = ["r" if i in (1, 3, 5) else "b" for i in ids]
    assert "".join(groups) in ("rrrbb", "bbrrr")
    assert out["order"] == sim.compute(specimens, {"palette": 1, "texture": 0})["order"]


def test_principal_coordinates_recover_a_line() -> None:
    x = np.array([0.0, 1.0, 3.0, 6.0])
    dist = np.abs(x[:, None] - x[None, :])
    m = sim.principal_coordinates(dist)
    got = np.array(m["x"])
    assert m["explained"][0] == pytest.approx(1.0)
    assert np.allclose(np.abs(got[:, None] - got[None, :]), dist, atol=1e-9)
    assert np.allclose(m["y"], 0, atol=1e-6)
    assert got[np.argmax(np.abs(got))] > 0  # sign convention


def test_auto_threshold_is_a_tukey_fence() -> None:
    t = sim.auto_threshold(np.array([0.1, 0.2, 0.3, 0.4, 0.5]))
    assert (t["q1"], t["q3"]) == pytest.approx((0.2, 0.4))
    assert t["value"] == pytest.approx(0.4 + 1.5 * 0.2)
    assert t["rule"] == "fence" and t["fence"] == t["value"]
    assert "Q3 + 1.5 × IQR" in sim.threshold_rule_text(t)


def test_auto_threshold_falls_back_to_the_95th_percentile() -> None:
    """Similarity 1.1: a fence of 1 or more can never be reached, so the 95th percentile of
    the pair similarities is used instead (numpy's linear interpolation)."""
    values = np.array([0.1, 0.2, 0.3, 0.4, 0.9, 0.95])  # Q1 0.225, Q3 0.775: fence 1.6
    t = sim.auto_threshold(values)
    assert t["fence"] == pytest.approx(0.775 + 1.5 * 0.55)
    assert t["rule"] == "p95"
    # Hand count: rank 0.95 × (6 − 1) = 4.75 → 0.9 + 0.75 × (0.95 − 0.9) = 0.9375.
    assert t["value"] == pytest.approx(0.9375) == t["p95"]
    text = sim.threshold_rule_text(t)
    assert "95th percentile" in text and "1.600" in text
    # Exactly 1 is unreachable in practice too: the fallback applies from 1 on.
    edge = sim.auto_threshold(np.array([0.0, 0.0, 0.4, 0.4]))  # Q1 0, Q3 0.4: fence 1.0
    assert edge["fence"] == pytest.approx(1.0) and edge["rule"] == "p95"


def test_near_duplicates_follow_the_threshold() -> None:
    snap = {"item_ids": [1, 2, 3], "similarity": [[1, 0.9, 0.2], [0.9, 1, 0.5], [0.2, 0.5, 1]]}
    assert sim.near_duplicates(snap, 0.95) == []
    assert [(p["a"], p["b"]) for p in sim.near_duplicates(snap, 0.8)] == [(1, 2)]
    assert len(sim.near_duplicates(snap, 0.0)) == 3


def test_texture_features_from_stored_values() -> None:
    structure = {
        "motifs": {"density_per_10k": 5.0, "diameter_median_px": None},
        "edges": {"density": 0.1},
        "contrast": {"rms": 0.2},
    }
    texture = {
        "entropy_bits": 2.0,
        "glcm": {"mean": {"contrast": 30.0, "homogeneity": 0.4}},
        "fft": {"high_freq_share": None},
    }
    f = sim.texture_features(structure, texture)
    assert f["print_scale"] == 0.0  # no motifs: no print scale (measured)
    # No square fitted inside the garment: not measured, so missing, never 0 (v1.2).
    assert f["high_freq_share"] is None and f["high_freq_rms"] is None
    structure["motifs"]["diameter_median_px"] = np.e - 1
    assert sim.texture_features(structure, texture)["print_scale"] == pytest.approx(1.0)


def test_a_missing_texture_value_is_left_out_not_read_as_zero() -> None:
    """v1.1 read an unmeasurable high-frequency energy as 0 (a plain garment). Specimen 1 is
    a busy print whose energy could not be measured: it must stay closest to specimen 2,
    the other busy print, and the scaler must use only measured values."""
    busy = {"edge_density": 2.0, "motif_density": 2.0, "contrast_rms": 2.0}
    plain = {"edge_density": -2.0, "motif_density": -2.0, "contrast_rms": -2.0}
    s1 = spec(1, [(GREY, 1.0)], **busy)
    s1 = sim.Specimen(1, 10, 11, 12, s1.palette, {**s1.texture, "high_freq_rms": None})
    s2 = spec(2, [(GREY, 1.0)], **busy, high_freq_rms=9.0)
    s3 = spec(3, [(GREY, 1.0)], **plain, high_freq_rms=1.0)
    v = sim.compute([s1, s2, s3], sim.DEFAULT_WEIGHTS)
    assert v["scaler"]["high_freq_rms"] == {"mean": 5.0, "sd": 4.0, "n": 2}
    assert v["features"][0]["texture_z"]["high_freq_rms"] is None
    d = np.array(v["texture_distance"])
    assert d[0, 1] < d[0, 2]
    # Pro-rated: s1 and s2 share 7 of 8 features and agree on all of them.
    assert d[0, 1] == pytest.approx(0.0, abs=1e-9)


def test_pro_rated_distance_equals_the_full_distance_when_nothing_is_missing() -> None:
    z = np.array([[0.0, 1.0, 2.0], [1.0, 1.0, 0.0], [3.0, -1.0, 2.0]])
    full = np.sqrt(((z[:, None, :] - z[None, :, :]) ** 2).sum(-1))
    assert np.allclose(sim.texture_distances(z), full)
    z[0, 2] = np.nan
    d = sim.texture_distances(z)
    assert d[0, 1] == pytest.approx(np.sqrt(3 / 2 * (1.0 + 0.0)))
    assert d[1, 2] == pytest.approx(full[1, 2])
