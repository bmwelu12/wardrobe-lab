# ruff: noqa: E501  (sentence templates read better unbroken)
"""Outfit explanations in a stylist's words, written from one outfit's own trace.

Every sentence comes from a rule the outfit passed and names the outfit's own pieces,
their recorded prints and categories, and their measured colours (as colour names). A rule
that did not pass, or did not apply, writes nothing. The numbers behind each sentence stay
in the trace, shown under Technical details.

Sentences are written for the default rules (by rule id). A passed preference this module
does not know (a rule the owner wrote) is shown in its own description.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

from wardrobe_lab.analysis.colour_space import delta_e00
from wardrobe_lab.styling.engine import Piece
from wardrobe_lab.styling.garments import category_words
from wardrobe_lab.styling.words import COLOUR_WORDS, colour_word, is_neutral

MIN_SHARE = 0.1  # the colours a piece is counted as having, as in the rules' colour checks


@dataclass(frozen=True)
class Line:
    rule: str
    text: str
    items: list[int]

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


# --- words ----------------------------------------------------------------------------


def label(p: Piece) -> str:
    """What the owner calls the piece: its name, else its print and category."""
    if p.name and p.name.strip():
        name = p.name.strip()
        return name[0].lower() + name[1:]
    family = p.print_family if p.is_print and p.print_family not in (None, "other") else ""
    kind = p.category or p.type or "piece"
    return f"{family} {kind}".strip() if family or p.category else f"piece No. {p.item_id:03d}"


def the(p: Piece) -> str:
    return f"the {label(p)}"


def plural(p: Piece) -> bool:
    last = label(p).split()[-1]
    return last.endswith("s") and not last.endswith("ss")


def verb(p: Piece, singular: str, many: str) -> str:
    return many if plural(p) else singular


def cap(s: str) -> str:
    return s[0].upper() + s[1:] if s else s


def colour(hx: str) -> str:
    return colour_word(hx)


def names_a_colour(p: Piece) -> bool:
    """The owner's name or category already says what colour (or print) it is."""
    return bool(set(label(p).lower().split()) & COLOUR_WORDS)


def ground(p: Piece) -> str | None:
    return p.hexes[0] if p.hexes else None


def with_colour(p: Piece) -> str:
    """'the black trousers', or 'the trousers in black' when the name says no colour."""
    g = ground(p)
    if g is None or names_a_colour(p):
        return the(p)
    return f"{the(p)} in {colour(g)}"


def listing(parts: Sequence[str]) -> str:
    if len(parts) <= 1:
        return "".join(parts)
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def closest(a: Piece, b: Piece) -> tuple[str, str] | None:
    """The pair of colours (one from each piece, each covering a tenth of it or more) that
    are closest, as HEX codes; the same pair the rules' 'closest colours' checks use."""
    ca = [
        (lab, hx)
        for (lab, share), hx in zip(a.palette, a.hexes, strict=False)
        if share >= MIN_SHARE
    ]
    cb = [
        (lab, hx)
        for (lab, share), hx in zip(b.palette, b.hexes, strict=False)
        if share >= MIN_SHARE
    ]
    if not ca or not cb:
        return None
    la = np.array([c[0] for c in ca], dtype=np.float64)
    lb = np.array([c[0] for c in cb], dtype=np.float64)
    d = delta_e00(la[:, None, :], lb[None, :, :])
    i, j = np.unravel_index(int(np.argmin(d)), d.shape)
    return ca[int(i)][1], cb[int(j)][1]


def shared(a_hex: str, b_hex: str) -> str:
    ca, cb = colour(a_hex), colour(b_hex)
    return ca if ca == cb else f"{ca} and {cb}"


def small(p: Piece) -> str:
    return {"shoe": "shoes", "bag": "a bag"}.get(p.type or "", "an accessory")


def garment_word(p: Piece) -> str:
    words = category_words(p.category)
    return words[-1] if words else "garment"


# --- sentences, one per passed rule ---------------------------------------------------


class _Outfit:
    def __init__(self, pieces: Sequence[Piece], trace: Sequence[Mapping[str, Any]]):
        self.pieces = list(pieces)
        self.by_id = {p.item_id: p for p in self.pieces}
        self.rules = {str(t["rule"]): t for t in trace}

    def passed(self, rule: str) -> Mapping[str, Any] | None:
        t = self.rules.get(rule)
        return t if t is not None and t.get("outcome") == "passed" else None

    def met(self, rule: str) -> list[list[Piece]]:
        """The pieces of each value that met the rule's bound, in trace order."""
        t = self.rules.get(rule)
        out: list[list[Piece]] = []
        for c in (t or {}).get("checks", []):
            for v in c.get("values", []):
                if v.get("meets") is True:
                    got = [self.by_id[i] for i in v.get("items", []) if i in self.by_id]
                    if got:
                        out.append(got)
        return out

    @property
    def prints(self) -> list[Piece]:
        # Garments first, then shoes, bags and accessories: the dominant print leads.
        return sorted((p for p in self.pieces if p.is_print), key=lambda p: p.type != "garment")

    @property
    def plain_garments(self) -> list[Piece]:
        order = {"bottom": 0, "top": 1, "knit": 2, "one-piece": 3, "outer": 4}
        return sorted(
            (p for p in self.pieces if not p.is_print and p.type == "garment"),
            key=lambda p: order.get(p.role or "", 5),
        )


def _statement(o: _Outfit) -> Line | None:
    t = o.rules.get("one-statement-print")
    if t is None or t.get("outcome") not in ("passed", "excused"):
        return None
    printed = [p for p in o.prints if p.type == "garment"]
    calm = [p for p in o.pieces if not p.is_print and ground(p) and is_neutral(ground(p) or "")]
    keeps = "keep" if len(calm) > 1 or (calm and plural(calm[0])) else "keeps"
    calm_text = listing([with_colour(p) for p in calm])
    if len(printed) == 1 and len(o.prints) == 1:
        g = printed[0]
        text = f"{cap(the(g))} {verb(g, 'is', 'are')} the one statement piece"
        if calm:
            text += (
                f"; {calm_text} {keeps} the rest calm, so the {g.print_family} print stands out."
            )
        else:
            text += ", so everything else stays plain around it."
        return Line("one-statement-print", text, [g.item_id, *(p.item_id for p in calm)])
    if not printed and len(o.prints) == 1:
        s = o.prints[0]
        text = f"{cap(the(s))} {verb(s, 'brings', 'bring')} the only print, a small dose of {s.print_family}"
        text += (
            f"; {calm_text} {keeps} everything else quiet." if calm else " against plain clothes."
        )
        return Line("one-statement-print", text, [s.item_id, *(p.item_id for p in calm)])
    # Two prints: the plain neutrals (other than the one already named as the break) give
    # them room.
    if o.passed("a-plain-break") is not None and o.plain_garments:
        calm = [p for p in calm if p is not o.plain_garments[0]]
    if len(o.prints) >= 2 and calm:
        keeps = "keep" if len(calm) > 1 or plural(calm[0]) else "keeps"
        return Line(
            "one-statement-print",
            f"{cap(listing([with_colour(p) for p in calm]))} {keeps} the rest neutral, so the two prints have room.",
            [p.item_id for p in calm],
        )
    return None


def _pairing(o: _Outfit) -> Line | None:
    if o.passed("tonal-print-pairing") is None or len(o.prints) < 2:
        return None
    a, b = o.prints[0], o.prints[1]
    ga, gb = ground(a), ground(b)
    if ga is None or gb is None:
        return None
    pa = a.metrics.get("print_intensity")
    pb = b.metrics.get("print_intensity")
    bold, soft = (a, b) if (pa or 0) >= (pb or 0) else (b, a)
    back = shared(ga, gb)
    lead = (
        f"{cap(a.print_family or 'print')} on {a.print_family} works here: "
        if a.print_family == b.print_family
        else ""
    )
    if (a.type == "garment") != (b.type == "garment") and o.passed("print-accents-share-a-colour"):
        return None  # the print-accent sentence already says what they share
    if (a.type == "garment") != (b.type == "garment"):
        # A print on shoes, a bag or an accessory never leads a printed garment, whatever
        # its measured intensity: the garment covers far more of the outfit.
        g, small_ = (a, b) if a.type == "garment" else (b, a)
        text = (
            f"{lead}{the(g)} and {the(small_)} share a close {back} background; "
            f"{the(g)} {verb(g, 'leads', 'lead')} and {the(small_)} {verb(small_, 'repeats', 'repeat')} the print in a smaller dose."
        )
    else:
        text = (
            f"{lead}{the(a)} and {the(b)} share a close {back} background, and {the(bold)} "
            f"{verb(bold, 'is', 'are')} the bolder print, so {verb(bold, 'it leads', 'they lead')} "
            f"while {the(soft)} {verb(soft, 'supports', 'support')} {verb(bold, 'it', 'them')}."
        )
    return Line("tonal-print-pairing", cap(text), [a.item_id, b.item_id])


def _accents(o: _Outfit) -> Line | None:
    if o.passed("print-accents-share-a-colour") is None:
        return None
    for g, s in o.met("print-accents-share-a-colour"):
        pair = closest(g, s)
        if pair is None:
            continue
        return Line(
            "print-accents-share-a-colour",
            f"The shared {shared(*pair)} tones bring {the(g)} and {the(s)} together, and a print "
            f"on {small(s)} reads quieter than one on a {garment_word(g)}, so the two don't compete.",
            [g.item_id, s.item_id],
        )
    return None


def _break(o: _Outfit) -> Line | None:
    if o.passed("a-plain-break") is None or len(o.prints) < 2 or not o.plain_garments:
        return None
    m, (a, b) = o.plain_garments[0], o.prints[:2]
    return Line(
        "a-plain-break",
        f"{cap(with_colour(m))} {verb(m, 'creates', 'create')} a visual break between "
        f"{the(a)} and {the(b)}.",
        [m.item_id, a.item_id, b.item_id],
    )


def _echo(o: _Outfit) -> Line | None:
    if o.passed("echo-the-ground") is None:
        return None
    for got in o.met("echo-the-ground"):
        pr = next((p for p in got if p.is_print), None)
        pl = next((p for p in got if not p.is_print), None)
        if pr is None or pl is None or ground(pr) is None or ground(pl) is None:
            continue
        cp, cl = colour(ground(pr) or ""), colour(ground(pl) or "")
        if names_a_colour(pl):
            text = f"{cap(the(pl))} {verb(pl, 'sits', 'sit')} close to the {cp} background of {the(pr)}, which ties the look together."
        elif cp == cl:
            text = f"{cap(the(pl))} {verb(pl, 'repeats', 'repeat')} the {cp} background of {the(pr)}, which ties the look together."
        else:
            text = f"The {cl} of {the(pl)} sits close to the {cp} background of {the(pr)}, which ties the look together."
        return Line("echo-the-ground", text, [pl.item_id, pr.item_id])
    return None


def _layering(o: _Outfit) -> Line | None:
    if o.passed("a-complete-outfit") is None or o.passed("layers-that-work") is None:
        return None
    by_role: dict[str, Piece] = {}
    for p in o.pieces:
        if p.role and p.role not in by_role:
            by_role[p.role] = p
    knit, top, dress, outer = (by_role.get(r) for r in ("knit", "top", "one-piece", "outer"))
    parts: list[str] = []
    used: list[int] = []
    if knit is not None and dress is not None:
        parts.append(
            f"Layer {the(knit)} over {the(dress)} so the {garment_word(dress)} shows below it like a skirt."
        )
        used += [knit.item_id, dress.item_id]
    elif knit is not None and top is not None:
        parts.append(f"Layer {the(knit)} over {the(top)}.")
        used += [knit.item_id, top.item_id]
    inner = knit or top or dress
    if outer is not None and inner is not None:
        parts.append(f"Wear {the(outer)} open over {the(inner)}.")
        used += [outer.item_id, inner.item_id]
    if not parts:
        return None
    return Line("a-complete-outfit", " ".join(parts), sorted(set(used)))


KNOWN = (_statement, _pairing, _accents, _break, _echo, _layering)
WRITTEN = {
    "one-statement-print",
    "tonal-print-pairing",
    "print-accents-share-a-colour",
    "a-plain-break",
    "echo-the-ground",
    "a-complete-outfit",
    "layers-that-work",
}


def explain(
    pieces: Mapping[int, Piece], item_ids: Sequence[int], trace: Sequence[Mapping[str, Any]]
) -> list[Line]:
    """The explanation of one outfit, from its own pieces and trace."""
    o = _Outfit([pieces[i] for i in item_ids if i in pieces], trace)
    lines = [line for f in KNOWN if (line := f(o)) is not None]
    for t in trace:  # a passed preference written by the owner speaks in its own words
        rid = str(t["rule"])
        if t.get("kind") == "preference" and t.get("outcome") == "passed" and rid not in WRITTEN:
            lines.append(Line(rid, str(t["description"]), []))
    return lines
