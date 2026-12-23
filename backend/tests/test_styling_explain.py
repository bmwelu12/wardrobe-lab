"""Outfit explanations: written per outfit from its own pieces and the rules it passed.

The two outfits from the bug report (a leopard jacket, leopard dress and red knit; a
leopard jacket, black trousers and zebra heels) once showed the same explanation, with an
oxblood accent the second outfit does not have. That accent came from a default rule that
scored outfits against the site's own oxblood (#6B1E24), a design colour; the rule is gone.
Colours here are HEX codes like those the colour analysis extracts.
"""

import itertools
import re
from pathlib import Path

import numpy as np
import pytest

from wardrobe_lab.analysis.colour_space import delta_e00, lab_from_srgb, srgb_from_hex
from wardrobe_lab.styling import default_yaml
from wardrobe_lab.styling import engine as eng
from wardrobe_lab.styling.explain import explain
from wardrobe_lab.styling.rules import parse
from wardrobe_lab.styling.words import colour_word

OXBLOOD = "#6B1E24"


def lab(hx: str) -> tuple[float, float, float]:
    v = lab_from_srgb(np.array(srgb_from_hex(hx), dtype=np.float64))
    return (float(v[0]), float(v[1]), float(v[2]))


def piece(
    i: int,
    name: str,
    type_: str,
    category: str,
    family: str,
    colours: list[tuple[str, float]],
    pii: float | None = None,
) -> eng.Piece:
    return eng.Piece(
        i,
        name,
        type_,
        category,
        family,
        tuple((lab(h), s) for h, s in colours),
        tuple(h for h, _ in colours),
        {"print_intensity": pii},
    )


WARDROBE = [
    piece(1, "Leopard jacket", "garment", "jacket", "leopard",
          [("#C49A6C", 0.55), ("#4C382B", 0.30), ("#1C1410", 0.15)], 1.2),
    piece(2, "Leopard dress", "garment", "dress", "leopard",
          [("#B8895A", 0.60), ("#3A2A21", 0.40)], 0.0),
    piece(3, "Red knit sweater", "garment", "knitwear", "none", [("#7A1F2B", 1.0)]),
    piece(4, "Black trousers", "garment", "trousers", "none", [("#141414", 1.0)]),
    piece(5, "Zebra heels", "shoe", "heels", "zebra", [("#F0ECE4", 0.55), ("#141414", 0.45)], 0.6),
    piece(6, "White shirt", "garment", "shirt", "none", [("#F2F0EA", 1.0)]),
    piece(7, "Camel trousers", "garment", "trousers", "none", [("#C29A70", 1.0)]),
    piece(8, "Black knit", "garment", "knitwear", "none", [("#181616", 1.0)]),
    piece(9, "Leopard bag", "bag", "shoulder bag", "leopard",
          [("#C8A070", 0.6), ("#2A1E18", 0.4)], -0.8),
    piece(10, "Black boots", "shoe", "boots", "none", [("#111111", 1.0)]),
    piece(11, "Denim skirt", "garment", "skirt", "none", [("#3B5A85", 1.0)]),
]  # fmt: skip
BY_ID = {p.item_id: p for p in WARDROBE}
RULES = parse(default_yaml())
CTX = eng.Context(WARDROBE)


def ev(*item_ids: int) -> eng.Evaluation:
    return eng.evaluate(RULES, CTX, [i - 1 for i in item_ids])


def lines(*item_ids: int) -> list[str]:
    return [x.text for x in explain(BY_ID, list(item_ids), ev(*item_ids).trace)]


def test_the_two_reported_outfits_now_read_differently() -> None:
    first = lines(1, 2, 3)  # leopard jacket, leopard dress, red knit
    second = lines(1, 6, 4, 5)  # leopard jacket, white shirt, black trousers, zebra heels
    assert ev(1, 2, 3).valid and ev(1, 6, 4, 5).valid
    assert first and second and not set(first) & set(second)
    text1, text2 = " ".join(first), " ".join(second)
    assert "red knit sweater" in text1 and "red knit" not in text2
    # Printed shoes never lead a printed garment.
    assert "zebra heels are the bolder" not in text2 and "the zebra heels lead" not in text2
    # No branding colour is claimed for either outfit.
    assert "oxblood" not in text1 + text2
    assert "Layer the red knit sweater over the leopard dress" in text1
    assert (
        "The black trousers create a visual break between the leopard jacket and the zebra heels."
        in second
    )
    assert "shared black tones bring the leopard jacket and the zebra heels together" in text2


def test_the_removed_rule_caught_leopard_browns() -> None:
    """Root cause of the false accent: the jacket's dark brown is 16.6 ΔE00 from the site's
    oxblood, inside the old rule's limit of 20, so the brand colour scored the outfit."""
    brown = delta_e00(np.array(lab("#4C382B")), np.array(lab(OXBLOOD)))
    assert 12 < float(brown) < 20
    assert "oxblood-accent" not in {t["rule"] for t in ev(1, 6, 4, 5).trace}


REPO = Path(__file__).resolve().parents[2]
TOKENS = REPO / "frontend" / "src" / "design" / "tokens.ts"
# Where the analysis and the outfit engine live; render.py draws Studio frames (design).
ENGINE = [
    "analysis", "styling", "experiments", "services/outfits.py", "api/guide.py",
    "api/styling.py", "services/collection.py", "services/similarity.py",
]  # fmt: skip
PALETTE = {"ivory", "ivory-deep", "espresso", "black", "oxblood", "oxblood-deep", "taupe", "bone"}


def test_the_design_palette_is_not_in_the_analysis_or_the_engine() -> None:
    names = re.findall(r'^\s*"?([a-z-]+)"?:\s*"(#[0-9A-Fa-f]{6})"', TOKENS.read_text(), re.M)
    hexes = {h.upper() for _, h in names}
    assert {n for n, _ in names} >= PALETTE and len(hexes) >= 8
    root = REPO / "backend" / "wardrobe_lab"
    for part in ENGINE:
        files = [root / part] if part.endswith(".py") else list((root / part).rglob("*"))
        for f in files:
            if f.suffix in (".py", ".yaml"):
                found = [h for h in hexes if h in f.read_text().upper()]
                assert not found, (f, found)
    assert "palette" not in default_yaml().lower()  # no rule refers to the site's palette


def test_a_garment_that_matches_a_design_colour_is_still_matched() -> None:
    """Legitimate colour matching stays: a plain skirt the brown of a print's ground still
    echoes it, even though that brown is also the site's espresso."""
    skirt = piece(20, "Brown skirt", "garment", "skirt", "none", [("#3A2A21", 1.0)])
    top = piece(
        21, "Leopard top", "garment", "top", "leopard", [("#3A2A21", 0.6), ("#C49A6C", 0.4)]
    )
    e = eng.evaluate(RULES, eng.Context([skirt, top]), [0, 1])
    assert e.valid and "echo-the-ground" in e.passed


def test_a_jacket_is_not_a_top() -> None:
    assert ev(1, 4, 5).rejected_by == ["a-complete-outfit"]  # jacket, trousers, heels


def test_every_line_is_backed_by_a_passed_rule_and_the_outfits_own_pieces() -> None:
    seen: dict[str, tuple[int, ...]] = {}
    valid = 0
    for n in (2, 3, 4):
        for combo in itertools.combinations(range(1, len(WARDROBE) + 1), n):
            e = ev(*combo)
            if not e.valid:
                continue
            valid += 1
            outcome = {t["rule"]: t["outcome"] for t in e.trace}
            got = explain(BY_ID, list(combo), e.trace)
            # Colour words an outfit may use: those of its own pieces' colours.
            own = {colour_word(h) for i in combo for h in BY_ID[i].hexes}
            for line in got:
                assert outcome[line.rule] in ("passed", "excused"), (combo, line)
                assert set(line.items) <= set(combo), (combo, line)
                for word in ("black", "cream", "tan", "brown", "white", "navy", "grey"):
                    if f" {word} " in f" {line.text} ".replace(",", " ") and word not in " ".join(
                        own
                    ):
                        names = " ".join(BY_ID[i].name or "" for i in combo).lower()
                        assert word in names, (combo, line.text)
                assert "oxblood" not in line.text, (combo, line.text)
            key = " ".join(x.text for x in got)
            if key:
                assert key not in seen, (combo, seen.get(key))
                seen[key] = combo
    assert valid > 20


def test_print_mixing_needs_balance() -> None:
    # Leopard jacket and leopard dress: same ground family, one clearly bolder.
    assert ev(1, 2, 3).valid
    # Zebra heels with the leopard jacket: printed shoes are not a second statement
    # garment, but they must share a colour with it (black here).
    assert ev(1, 6, 4, 5).valid
    assert (
        ev(1, 6, 4, 5).trace[
            [t["rule"] for t in ev(1, 6, 4, 5).trace].index("print-accents-share-a-colour")
        ]["outcome"]
        == "passed"
    )
    # Three prints is too many.
    assert "at-most-two-prints" in ev(1, 2, 3, 5).rejected_by


def test_single_print_outfits_explain_the_statement_and_the_echo() -> None:
    got = lines(1, 8, 7)  # leopard jacket, black knit, camel trousers
    assert got[0].startswith("The leopard jacket is the one statement piece")
    assert any("camel trousers" in x and "tan background of the leopard jacket" in x for x in got)
    assert "Wear the leopard jacket open over the black knit." in got


def test_a_rule_the_owner_wrote_speaks_in_its_own_words() -> None:
    text = default_yaml() + (
        '\n  - id: black-boots\n    kind: preference\n    description: "Black boots, always."\n'
        "    weight: 0.5\n    checks:\n      - count: { where: { category: boots }, min: 1 }\n"
    )
    rs = parse(text)
    e = eng.evaluate(rs, eng.Context(WARDROBE), [1, 2, 9])
    got = explain(BY_ID, [2, 3, 10], e.trace)
    assert got[-1].text == "Black boots, always." and got[-1].items == []


@pytest.mark.parametrize(
    "hx,word", [("#141414", "black"), ("#C49A6C", "tan"), ("#F2F0EA", "cream")]
)
def test_colour_words(hx: str, word: str) -> None:
    assert colour_word(hx) == word
