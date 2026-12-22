"""Experiment 001 findings on a fixture collection with hand-computed answers."""

import json
from datetime import date

import numpy as np
import pytest

from wardrobe_lab.experiments.e001_obsession import compute as e
from wardrobe_lab.experiments.e001_obsession import metrics as m
from wardrobe_lab.services.similarity import TEXTURE_KEYS, Specimen

FAMILIES = ["leopard"] * 6 + ["zebra"] * 2 + ["snake"] * 2


def specimen(i: int) -> Specimen:
    """Piece i: a grey ground getting lighter with i, a camel print colour, and texture
    metrics that all grow with i (so the Print Intensity Index ranks by i)."""
    ground = (30.0 + 4 * i, 0.0, 0.0)
    return Specimen(
        item_id=i,
        colour_result=100 + i,
        print_result=200 + i,
        texture_result=300 + i,
        palette=((ground, 0.7), ((60.0, 12.0, 32.0), 0.3)),
        texture={k: float(i) * (1 + j) for j, k in enumerate(TEXTURE_KEYS)},
    )


def collection(n: int = 10, dated: bool = True) -> e.Collected:
    records = [
        e.Record(
            item_id=i,
            family=FAMILIES[i - 1],
            acquired_on=date(2016 + i, 1, 1) if dated else None,
            times_worn=12 if i >= 9 else None,
        )
        for i in range(1, 11)
    ]
    records.append(e.Record(item_id=11, family="none", acquired_on=None, times_worn=None))
    return e.Collected(
        as_of=date(2027, 1, 1),
        total_items=11,
        records=records,
        specimens=[specimen(i) for i in range(1, n + 1)],
    )


def by_key(result: dict) -> dict[str, dict]:
    return {f["key"]: f for f in result["findings"]}


def test_findings_on_the_fixture_collection() -> None:
    res = e.compute(collection())
    f = by_key(res)
    assert [x["number"] for x in res["findings"]] == list(range(1, 11))
    assert all(x["status"] == "ok" for x in res["findings"]), [
        (x["key"], x["reason"]) for x in res["findings"] if x["status"] != "ok"
    ]

    # Print share: 10 print pieces of 11 catalogued (one partner piece).
    assert f["print_share"]["value"] == pytest.approx(10 / 11)
    assert f["print_share"]["display"] == "90.9%" and f["print_share"]["kinds"] == ["recorded"]

    # Family mix: 6 leopard, 2 zebra, 2 snake.
    # H = −(0.6 ln 0.6 + 2 × 0.2 ln 0.2) = 0.306495 + 0.643775 = 0.950271; e^H = 2.5864
    assert f["family_mix"]["value"] == pytest.approx(2.5864, abs=1e-4)
    assert f["family_mix"]["n"] == 10

    # Wear rate, 12 wears each up to 2027-01-01: piece 10 in 365 days (11.991786 months)
    # → 1.000685; piece 9 in 730 days (23.983573 months) → 0.500342; median 0.750514.
    assert f["wear_rate"]["value"] == pytest.approx(0.750514, abs=1e-6)
    assert f["wear_rate"]["n"] == 2 and f["wear_rate"]["items"] == [10, 9]

    # Print Intensity Index grows with i: piece 10 boldest, piece 1 quietest.
    assert f["intensity"]["items"] == list(range(10, 0, -1))
    assert f["intensity"]["display"] == "No. 010"

    # Escalation: later pieces are bolder throughout, so ρ = 1 and p is the minimum.
    esc = f["escalation"]
    assert esc["kinds"] == ["measured", "recorded"]
    assert esc["n"] == 10 and esc["value"] == pytest.approx(1)
    p = float(next(s["value"] for s in esc["stats"] if s["label"] == "Permutation p"))
    assert p <= 3 / 10_001

    # Ground spread: the median of the grey grounds' pairwise ΔE00.
    grounds = [(30.0 + 4 * i, 0.0, 0.0) for i in range(1, 11)]
    assert f["ground_spread"]["value"] == pytest.approx(
        m.median_pairwise_delta_e00(grounds), abs=1e-6
    )

    # Palette: every piece has the same camel at 30 %, so camel and the greys share it.
    pal = f["collection_palette"]
    assert pal["value"] == len(pal["chart"]["rows"])
    assert sum(r["value"] for r in pal["chart"]["rows"]) == pytest.approx(1)
    conc = f["palette_concentration"]
    shares = [r["value"] for r in pal["chart"]["rows"]]
    assert conc["value"] == pytest.approx(m.hhi(shares)[1], abs=1e-4)

    # Redundancy and distinctiveness agree: distinctiveness = 1 − nearest similarity.
    dis = f["distinctiveness"]
    assert len(dis["chart"]["rows"]) == 10
    flagged = {r["item_id"] for r in dis["chart"]["rows"] if r["highlight"]}
    assert flagged == set(f["redundancy"]["items"])
    assert f["redundancy"]["value"] == pytest.approx(len(flagged) / 10)


def test_profile_axes_are_percentiles_against_nulls() -> None:
    res = e.compute(collection())
    axes = res["profile"]["axes"]
    assert [a["key"] for a in axes] == [
        "concentration",
        "ground",
        "redundancy",
        "escalation",
        "family",
    ]
    for a in axes:
        assert a["status"] == "ok", a
        assert 0 <= a["percentile"] <= 100
        assert a["null"]["seed"] == 42 and a["null"]["draws"] >= 1000
    esc = next(a for a in axes if a["key"] == "escalation")
    # ρ = 1 beats every shuffled order but the rare exact matches.
    assert esc["percentile"] > 99
    fam = next(a for a in axes if a["key"] == "family")
    # Uniform draws over 9 families are more diverse than 6/2/2 almost always.
    assert fam["percentile"] > 90
    assert "not combined" in res["profile"]["reading"]


def test_compute_is_deterministic() -> None:
    a = json.dumps(e.compute(collection()), sort_keys=True)
    b = json.dumps(e.compute(collection()), sort_keys=True)
    assert a == b


def test_small_collections_report_what_is_missing() -> None:
    res = e.compute(collection(n=2, dated=False))
    f = by_key(res)
    assert f["print_share"]["status"] == "ok"  # records do not need measurements
    assert f["family_mix"]["status"] == "ok"
    for key in ("collection_palette", "redundancy", "intensity", "ground_spread"):
        assert f[key]["status"] == "insufficient"
        assert f[key]["reason"] == "needs at least 3 measured print pieces; 2 so far"
        assert f[key]["value"] is None
    assert f["escalation"]["reason"].startswith("needs at least 10")
    axes = {a["key"]: a for a in res["profile"]["axes"]}
    assert axes["concentration"]["percentile"] is None
    assert axes["family"]["status"] == "ok"


def test_unrecorded_families_do_not_count_as_zero_prints() -> None:
    c = collection(n=3)
    c.records = [e.Record(r.item_id, None, None, None) for r in c.records]
    f = by_key(e.compute(c))
    assert f["print_share"]["status"] == "insufficient"
    assert "no print family is recorded" in f["print_share"]["reason"]


def test_fixture_grounds_are_hand_checkable() -> None:
    # Neighbouring grounds differ by 4 L*; spot-check one pair by the ΔE00 formula:
    # L 34 vs 38 at L̄ = 36: S_L = 1 + 0.015·196 / √(20 + 196) = 1.200041 → 3.3332
    assert m.pairwise_delta_e00([(34, 0, 0), (38, 0, 0)])[0] == pytest.approx(3.3332, abs=1e-4)
    assert np.isfinite(e.compute(collection())["findings"][3]["value"])


def _without_energy(c: e.Collected, ids: set[int]) -> e.Collected:
    c.specimens = [
        Specimen(
            s.item_id,
            s.colour_result,
            s.print_result,
            s.texture_result,
            s.palette,
            {**s.texture, "high_freq_rms": None} if s.item_id in ids else s.texture,
        )
        for s in c.specimens
    ]
    return c


def test_a_piece_with_an_unmeasured_component_gets_no_intensity_not_zero() -> None:
    f = by_key(e.compute(_without_energy(collection(), {10})))["intensity"]
    assert f["status"] == "ok" and 10 not in f["items"] and f["n"] == 9
    assert f["display"] == "No. 009"  # ranked among the measured, not pulled to the bottom
    assert any(s["label"].startswith("No index") and "010" in s["value"] for s in f["stats"])


def test_too_few_complete_pieces_withholds_the_intensity_index() -> None:
    res = e.compute(_without_energy(collection(n=4), {1, 2}))  # used to raise IndexError
    f = by_key(res)["intensity"]
    assert f["status"] == "insufficient" and f["value"] is None
    assert "every intensity component" in f["reason"] and "2 so far" in f["reason"]
