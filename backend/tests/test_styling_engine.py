"""The outfit engine: one test per check type, rule outcomes, scoring, pruning and a
golden test for the default rule set on a hand-made wardrobe (tests/fixtures/wardrobe.py)."""

import itertools
import math

import numpy as np
import pytest

from tests.fixtures.wardrobe import BLACK, CAMEL, CAMEL_LIGHT, wardrobe
from wardrobe_lab.analysis.colour_space import delta_e00, lab_from_srgb, srgb_from_hex
from wardrobe_lab.styling import default_yaml
from wardrobe_lab.styling import engine as eng
from wardrobe_lab.styling.rules import Check, RuleSet, parse

CTX = eng.Context(wardrobe())


def ix(*item_ids: int) -> list[int]:
    return [i - 1 for i in item_ids]  # pieces are items 1…8, in order


def check(spec: dict) -> Check:
    return Check.model_validate(spec)


def de(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return float(delta_e00(np.array(a), np.array(b)))


# --- count ----------------------------------------------------------------------------


def test_count_matches_recorded_fields() -> None:
    c = check({"count": {"where": {"print": True}, "max": 1}})
    r = eng.run_check(CTX, c, ix(1, 4, 7))
    assert r.status == "pass" and r.values[0]["items"] == [1] and r.values[0]["value"] == 1
    assert r.values[0]["kind"] == "recorded"
    r = eng.run_check(CTX, c, ix(1, 2, 4))
    assert r.status == "fail" and r.values[0]["items"] == [1, 2]
    # Lists are alternatives; categories ignore case.
    c = check({"count": {"where": {"category": ["Coat", "skirt"]}, "min": 2}})
    assert eng.run_check(CTX, c, ix(1, 2)).status == "pass"
    assert eng.run_check(CTX, c, ix(1, 3)).status == "fail"


def test_unrecorded_print_family_counts_as_print() -> None:
    p = wardrobe()[0]
    unrecorded = eng.Piece(9, None, "garment", "coat", None, p.palette)
    ctx = eng.Context([*wardrobe(), unrecorded])
    c = check({"count": {"where": {"print": True}, "min": 1}})
    assert eng.run_check(ctx, c, [3, 8]).status == "pass"  # knitwear + the unrecorded piece


# --- colour distance ------------------------------------------------------------------


def test_colour_distance_between_ground_colours() -> None:
    c = check({"colour_distance": {"between": [{"print": True}, {"print": False}], "max": 15}})
    r = eng.run_check(CTX, c, ix(1, 5))  # camel leopard with black trousers
    assert r.status == "fail"
    assert r.values[0]["value"] == pytest.approx(de(CAMEL, BLACK), abs=0.01)
    assert r.values[0]["kind"] == "measured" and r.values[0]["items"] == [1, 5]
    r = eng.run_check(CTX, c, ix(1, 4, 5))  # any pair: the camel knit echoes the ground
    assert r.status == "pass" and [v["meets"] for v in r.values] == [True, False]
    c_all = check(
        {
            "colour_distance": {
                "between": [{"print": True}, {"print": False}],
                "max": 15,
                "require": "all",
            }
        }
    )
    assert eng.run_check(CTX, c_all, ix(1, 4, 5)).status == "fail"
    # No pair to compare: the check does not apply.
    assert eng.run_check(CTX, c, ix(4, 5)).status == "n/a"


def test_colour_distance_to_a_fixed_colour_uses_qualifying_colours() -> None:
    target = lab_from_srgb(np.array(srgb_from_hex("#6B1E24"), dtype=np.float64))
    c = check({"colour_distance": {"to": "#6b1e24", "colour": "any", "max": 20}})
    r = eng.run_check(CTX, c, ix(5, 6))
    assert r.status == "pass"
    oxblood_bag = wardrobe()[5].palette[0][0]
    assert r.values[1]["value"] == pytest.approx(de(oxblood_bag, tuple(target)), abs=0.01)
    # Near-black: the bag's black covers 10 %, so with min_share 0.2 only its oxblood
    # counts (ΔE 26.3); with 0.05 its black counts too (ΔE 7.1, like the black boots).
    near_black = {"to": "#0F0D0C", "colour": "any", "max": 10}
    c = check({"colour_distance": {**near_black, "min_share": 0.2}})
    assert eng.run_check(CTX, c, ix(6)).status == "fail"
    assert eng.run_check(CTX, c, ix(7)).status == "pass"
    c = check({"colour_distance": {**near_black, "min_share": 0.05}})
    assert eng.run_check(CTX, c, ix(6)).status == "pass"


# --- metric difference ----------------------------------------------------------------


def test_metric_difference_and_missing_values() -> None:
    c = check(
        {
            "metric_difference": {
                "metric": "print_intensity",
                "between": [{"print": True}, {"print": True}],
                "min": 1.0,
            }
        }
    )
    r = eng.run_check(CTX, c, ix(1, 2))
    assert r.status == "pass"
    assert r.values[0]["value"] == pytest.approx(1.7) and r.values[0]["operands"] == [1.5, -0.2]
    assert eng.run_check(CTX, c, ix(1, 3)).status == "fail"  # |1.5 − 1.0| = 0.5
    # A piece without a value makes the pair unknown, never a pass.
    c_any = check(
        {"metric_difference": {"metric": "print_intensity", "between": [{}, {}], "min": 0}}
    )
    assert eng.run_check(CTX, c_any, ix(4, 5)).status == "unknown"


# --- combination ----------------------------------------------------------------------


def test_combination_require_and_forbid() -> None:
    c = check(
        {
            "combination": {
                "require": [{"type": "garment"}],
                "forbid": [[{"category": "dress"}, {"category": ["skirt", "trousers"]}]],
            }
        }
    )
    assert eng.run_check(CTX, c, ix(8, 7)).status == "pass"
    assert eng.run_check(CTX, c, ix(6, 7)).status == "fail"  # bag and boots, no garment
    r = eng.run_check(CTX, c, ix(8, 5))  # dress with trousers
    assert r.status == "fail" and r.values[-1]["items"] == [8, 5]


# --- rules, scores, pruning -----------------------------------------------------------


def rules(text: str) -> RuleSet:
    return parse(text)


TWO = """
version: 1
size: {min: 2, max: 3}
rules:
  - id: no-two-prints
    kind: constraint
    description: one print
    checks: [{count: {where: {print: true}, max: 1}}]
    unless: tonal
  - id: tonal
    kind: preference
    description: tonal prints
    weight: 3
    checks:
      - colour_distance: {between: [{print: true}, {print: true}], max: 12, require: all}
  - id: black-shoe
    kind: preference
    description: black boots
    weight: 1
    checks: [{count: {where: {type: shoe}, min: 1}}]
"""


def test_unless_excuses_a_constraint_and_scores_are_weight_shares() -> None:
    rs = rules(TWO)
    ev = eng.evaluate(rs, CTX, ix(1, 2, 7))  # two tonal leopards and boots
    assert ev.valid and ev.passed == ["tonal", "black-shoe"] and ev.score == 1.0
    t = {x["rule"]: x for x in ev.trace}
    assert t["no-two-prints"]["outcome"] == "excused"
    assert t["no-two-prints"]["excused_by"] == "tonal"
    ev = eng.evaluate(rs, CTX, ix(1, 3))  # camel leopard with white zebra: not tonal
    assert not ev.valid and ev.rejected_by == ["no-two-prints"]
    ev = eng.evaluate(rs, CTX, ix(1, 7))
    assert ev.valid and ev.score == pytest.approx(0.25)
    assert {x["rule"]: x["outcome"] for x in ev.trace}["tonal"] == "does not apply"


def test_pruning_counts_every_candidate_once() -> None:
    rs = rules(default_yaml())
    out = eng.recommend(rs, wardrobe())
    s = out["stats"]
    assert s["candidates"] == sum(math.comb(8, k) for k in (2, 3, 4)) == 154
    assert s["pruned"] + s["evaluated"] == s["candidates"]
    assert s["rejected"] + s["valid"] == s["evaluated"]
    assert sum(s["rejected_by"].values()) == s["pruned"] + s["rejected"]
    # Brute force agrees on which outfits are valid.
    valid = [
        c
        for k in (2, 3, 4)
        for c in itertools.combinations(range(8), k)
        if eng.evaluate(rs, CTX, c).valid
    ]
    assert len(valid) == s["valid"]


def test_fast_ranking_path_matches_the_full_trace() -> None:
    rs = rules(default_yaml())
    for k in (2, 3, 4):
        for c in itertools.combinations(range(8), k):
            fast, full = eng.evaluate(rs, CTX, c, detail=False), eng.evaluate(rs, CTX, c)
            assert fast.valid == full.valid
            if full.valid:
                assert (fast.score, fast.passed) == (full.score, full.passed)


def test_evaluate_set_for_a_manual_choice() -> None:
    rs = rules(default_yaml())
    out = eng.evaluate_set(rs, wardrobe(), [5, 1, 4])  # trousers, the coat, the knit
    assert out["item_ids"] == [1, 4, 5] and out["valid"] and out["passed"] == ["echo-the-ground"]
    out = eng.evaluate_set(rs, wardrobe(), [5, 1])  # a coat is not a top
    assert out["rejected_by"] == ["a-complete-outfit"]
    out = eng.evaluate_set(rs, wardrobe(), [4, 5])
    assert not out["valid"] and out["rejected_by"] == ["features-a-print"]
    with pytest.raises(ValueError, match=r"No\. 042"):
        eng.evaluate_set(rs, wardrobe(), [1, 42])


# --- golden ---------------------------------------------------------------------------


def test_default_rule_set_golden() -> None:
    """The default rules on the fixture wardrobe. Single-print outfits score out of
    0.8 + 1.0 = 1.8; two-print outfits also count a-plain-break (0.6), out of 2.4.
    Only complete outfits remain: a top (the knit) with a bottom, or the dress; the coat
    is never the top, and the skirt never goes with the trousers."""
    out = eng.recommend(rules(default_yaml()), wardrobe())
    assert out["stats"] == {
        "pieces": 8,
        "candidates": 154,
        "pruned": 69,
        "evaluated": 85,
        "rejected": 61,
        "valid": 24,
        "rejected_by": {
            "a-complete-outfit": 39,
            "layers-that-work": 42,
            "one-bottom": 21,
            "one-outer-layer": 0,
            "one-of-each-accessory": 0,
            "no-shorts-with-sneakers": 0,
            "features-a-print": 4,
            "one-statement-print": 18,
            "at-most-two-prints": 6,
            "print-accents-share-a-colour": 0,
        },
    }
    got = [(o["item_ids"], o["score"]) for o in out["outfits"]]
    assert got == [
        ([1, 2, 4], 1.0),
        ([1, 2, 4, 6], 1.0),
        ([1, 2, 4, 7], 1.0),
        ([2, 4], round(1.0 / 1.8, 6)),
        ([4, 8], round(1.0 / 1.8, 6)),  # the knit over the dress
        ([1, 4, 5], round(1.0 / 1.8, 6)),  # the coat over the knit, with trousers
        ([2, 4, 6], round(1.0 / 1.8, 6)),
        ([2, 4, 7], round(1.0 / 1.8, 6)),
        ([4, 6, 8], round(1.0 / 1.8, 6)),
        ([4, 7, 8], round(1.0 / 1.8, 6)),
        ([1, 4, 5, 6], round(1.0 / 1.8, 6)),
        ([1, 4, 5, 7], round(1.0 / 1.8, 6)),
    ]
    ids = [o["item_ids"] for o in out["outfits"]]
    assert [1, 4, 6] not in ids  # coat, knit and bag: no bottom
    assert not any({2, 5} <= set(i) for i in ids)  # never a skirt with trousers
    top = {x["rule"]: x for x in out["outfits"][0]["trace"]}
    assert top["one-statement-print"]["outcome"] == "excused"
    tonal = top["tonal-print-pairing"]["checks"]
    assert tonal[0]["values"][0]["value"] == pytest.approx(de(CAMEL, CAMEL_LIGHT), abs=0.01)
    assert tonal[1]["values"][0]["value"] == pytest.approx(1.7)
    assert all(v["kind"] == "measured" for c in tonal for v in c["values"])


def test_a_preference_the_owner_writes_changes_the_recommendations() -> None:
    """An explicitly written personal preference (here: deep red accents, which the tote
    happens to be) is a legitimate colour match and re-ranks the outfits."""
    base = eng.recommend(rules(default_yaml()), wardrobe())
    mine = default_yaml() + (
        "\n  - id: deep-red-accent\n    kind: preference\n"
        '    description: "I like a deep red accent."\n    weight: 3.0\n    checks:\n'
        '      - colour_distance: { to: "#6A1F25", colour: any, min_share: 0.1, max: 12 }\n'
    )
    out = eng.recommend(rules(mine), wardrobe())
    assert [o["item_ids"] for o in out["outfits"]] != [o["item_ids"] for o in base["outfits"]]
    assert all(6 in o["item_ids"] for o in out["outfits"][:4])  # the deep red tote now leads


def test_complete_outfits_and_layers_from_recorded_categories() -> None:
    rs = rules(default_yaml())
    base = wardrobe()
    knit, trousers = base[3], base[4]  # items 4 and 5, plain

    def piece(i: int, category: str | None, family: str = "none") -> eng.Piece:
        return eng.Piece(i, None, "garment", category, family, knit.palette)

    pieces = [knit, trousers, piece(20, "jacket", "leopard"), piece(21, "jacket")]
    pieces += [piece(22, "shorts"), piece(23, "skirt"), piece(24, "dress", "leopard")]
    pieces += [piece(25, "jumpsuit"), piece(26, "shirt"), piece(27, "blouse")]
    pieces += [piece(28, "cape"), piece(29, None)]
    pieces += [eng.Piece(40, None, "shoe", "heels", "zebra", knit.palette)]
    ids = {p.item_id: i for i, p in enumerate(pieces)}
    ctx = eng.Context(pieces)

    def ev(*item_ids: int) -> eng.Evaluation:
        return eng.evaluate(rs, ctx, [ids[i] for i in item_ids])

    # A jacket is never the top: jacket, trousers and heels is not a whole outfit.
    assert ev(20, 5, 40).rejected_by == ["a-complete-outfit"]
    assert ev(20, 26, 5).valid  # with a shirt under the jacket it is
    assert ev(20, 4, 22).valid  # knitwear is a top too, here with shorts
    assert ev(24, 4).valid  # knitwear over a dress
    assert ev(24, 4, 21).valid  # …and a jacket over both
    assert ev(24, 26).rejected_by == ["layers-that-work"]  # a shirt and a dress
    assert ev(24, 23).rejected_by == ["layers-that-work"]  # a dress and a skirt
    assert ev(24, 25).rejected_by == ["layers-that-work"]  # a dress and a jumpsuit
    assert ev(20, 26, 27, 5).rejected_by == ["layers-that-work"]  # two shirts
    assert ev(20, 21, 26, 5).rejected_by == ["one-outer-layer"]
    assert ev(20, 26, 23, 5).rejected_by == ["one-bottom"]  # a skirt with trousers
    assert ev(20, 26, 22, 23).rejected_by == ["one-bottom"]
    # A category that names no role might be the missing piece: the check does not apply.
    assert ev(20, 28, 5).valid and ev(20, 29, 5).valid


def test_bottoms_and_sneakers_rules_match_whole_words_of_the_category() -> None:
    rs = rules(default_yaml())
    knit = wardrobe()[3]  # item 4, plain knitwear: the top

    def piece(i: int, category: str, kind: str = "garment") -> eng.Piece:
        return eng.Piece(i, None, kind, category, "leopard" if i == 30 else "none", knit.palette)

    pieces = [
        knit,
        piece(30, "jacket"),
        piece(31, "trousers"),
        piece(32, "Wide-leg jeans"),
        piece(33, "shorts"),
        piece(34, "denim shorts"),
        piece(35, "sneakers", "shoe"),
        piece(36, "boots", "shoe"),
        piece(37, "Denim jacket"),
    ]
    ids = {p.item_id: i for i, p in enumerate(pieces)}
    ctx = eng.Context(pieces)

    def ev(*item_ids: int) -> eng.Evaluation:
        return eng.evaluate(rs, ctx, [ids[i] for i in item_ids])

    assert ev(30, 4, 31, 32).rejected_by == ["one-bottom"]
    assert ev(30, 4, 33, 34).rejected_by == ["one-bottom"]
    assert ev(30, 4, 33, 31).rejected_by == ["one-bottom"]  # shorts with trousers neither
    assert ev(30, 34, 35).rejected_by == ["a-complete-outfit", "no-shorts-with-sneakers"]
    assert ev(30, 4, 34, 35).rejected_by == ["no-shorts-with-sneakers"]
    assert ev(30, 37, 4, 31).rejected_by == ["one-outer-layer"]  # "denim jacket" is a jacket
    assert ev(30, 4, 34, 36).valid  # shorts with boots
    assert ev(30, 4, 31, 35).valid  # trousers with sneakers
