"""The guided workflow's Discover step: the headline findings of Experiment 001, ready to
present to a fashion audience.

Nothing here is a new measurement. Every number is read from the Experiment 001 snapshot of
the collection as it is now (the same one the Findings page shows), or recomputed with the
same functions on the same inputs:

- Most common print: the recorded print-family counts (finding "family_mix").
- Dominant palette: the collection palette (finding "collection_palette").
- Most alike pair and most distinctive piece: the similarity matrix of the measured print
  pieces with the default weights, which is exactly what findings "redundancy" and
  "distinctiveness" are computed from.
- Recurring colour: print pieces whose ground colours (each piece's largest colour, as in
  finding "ground_spread") lie within 5 ΔE00 of each other, linked in groups. 5 ΔE00 is the
  similarity method's existing shared-colour distance (SHARED_DELTA_E00); no new threshold.

A highlight that cannot be supported yet says why and carries no numbers.
"""

from __future__ import annotations

from typing import Any, Literal

import numpy as np
from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select

from wardrobe_lab.analysis.colour import nearest_name
from wardrobe_lab.analysis.colour_space import delta_e00
from wardrobe_lab.api.deps import SessionDep
from wardrobe_lab.experiments.e001_obsession import compute as e001c
from wardrobe_lab.services import experiments, sessions, views
from wardrobe_lab.services import similarity as sim
from wardrobe_lab.storage.models import Item
from wardrobe_lab.vocab import PrintFamily

router = APIRouter(tags=["guide"])

HighlightKey = Literal["common_print", "palette", "similar_pair", "distinctive", "recurring_colour"]


class GuidePiece(BaseModel):
    id: int
    catalogue_number: int
    name: str | None
    type: str | None
    category: str | None
    print_family: str | None
    cutout: str | None
    measured: bool
    # Measured on a rectangle of its print chosen by the owner, not the whole piece.
    section: bool = False


class GuideColour(BaseModel):
    hex: str
    name: str
    share: float
    items: list[int] = []


class GuideFamily(BaseModel):
    family: str
    count: int
    share: float


class GuideHighlight(BaseModel):
    key: HighlightKey
    kind: Literal["measured", "recorded"]
    finding: str
    available: bool
    reason: str | None = None
    n: int = 0
    value: float | None = None
    reference: float | None = None
    flagged: bool = False
    items: list[int] = []
    colours: list[GuideColour] = []
    families: list[GuideFamily] = []


class GuideWaiting(BaseModel):
    item_id: int
    reason: str


class DiscoverOut(BaseModel):
    experiment_version: str
    snapshot_id: int
    pieces_total: int
    print_pieces: int
    partner_pieces: int
    measured: int
    min_n: int
    needs_details: list[int]
    waiting: list[GuideWaiting]
    basis_note: str | None
    highlights: list[GuideHighlight]
    pieces: list[GuidePiece]


def _hex(lab: Any) -> str:
    return str(e001c._hex(lab))


def _is_section(item: Item) -> bool:
    mask = item.primary_photo.current_mask
    ops: Any = (mask.corrections or {}).get("ops") if mask is not None else None
    return isinstance(ops, list) and any(isinstance(o, dict) and o.get("op") == "area" for o in ops)


def recurring_groups(
    grounds: list[tuple[int, tuple[float, float, float]]], within: float
) -> list[list[int]]:
    """Single-link groups of pieces whose ground colours lie within `within` ΔE00 of another
    in the group; largest first, then by lowest item id. Singletons are left out."""
    n = len(grounds)
    parent = list(range(n))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    labs = np.asarray([g[1] for g in grounds], dtype=np.float64)
    for i in range(n):
        for j in range(i + 1, n):
            if float(delta_e00(labs[i][None, :], labs[j][None, :])[0]) < within:
                parent[find(i)] = find(j)
    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    out = [sorted(grounds[i][0] for i in g) for g in groups.values() if len(g) >= 2]
    return sorted(out, key=lambda g: (-len(g), g[0]))


@router.get("/guide/discover", response_model=DiscoverOut)
def discover(session: SessionDep) -> DiscoverOut:
    exp = experiments.get("e001")
    snap = experiments.run(session, exp, {})
    v: dict[str, Any] = dict(snap.values)
    by_key = {f["key"]: f for f in v["findings"]}
    collected = e001c.collect(session, {"as_of": v["as_of"]})
    specs = collected.specimens
    n = len(specs)
    too_few = f"needs at least {e001c.MIN_N} measured print pieces; {n} so far"

    items = sorted(session.scalars(select(Item)).unique().all(), key=lambda i: i.id)
    all_measured = {s.item_id for s in sim.gather(session)[0]}
    pieces = []
    needs_details = []
    for item in items:
        rec = item.record
        fam = rec.print_family.value if rec and rec.print_family else None
        typ = rec.type.value if rec and rec.type else None
        if fam is None or typ is None:
            needs_details.append(item.id)
        pieces.append(
            GuidePiece(
                id=item.id,
                catalogue_number=item.catalogue_number,
                name=rec.name if rec else None,
                type=typ,
                category=rec.category if rec else None,
                print_family=fam,
                cutout=views.cutout_url(item.primary_photo),
                measured=item.id in all_measured,
                section=_is_section(item),
            )
        )
    fams = [p.print_family for p in pieces]
    waiting = [
        GuideWaiting(item_id=x["item_id"], reason=x["reason"])
        for x in collected.excluded
        if not str(x["reason"]).startswith("partner piece")
    ]

    highlights: list[GuideHighlight] = []

    # Most common print (recorded).
    fm = by_key["family_mix"]
    h = GuideHighlight(key="common_print", kind="recorded", finding="family_mix", available=False)
    if fm["status"] == "ok":
        rows = fm["chart"]["rows"]
        total = sum(int(r["value"]) for r in rows)
        top = rows[0]["label"]
        h.available = True
        h.n = total
        h.families = [
            GuideFamily(family=r["label"], count=int(r["value"]), share=r["value"] / total)
            for r in rows
        ]
        h.value = rows[0]["value"] / total
        h.items = [p.id for p in pieces if p.print_family == top]
    else:
        h.reason = fm["reason"]
    highlights.append(h)

    # Dominant palette (measured).
    cp = by_key["collection_palette"]
    h = GuideHighlight(
        key="palette", kind="measured", finding="collection_palette", available=False
    )
    if cp["status"] == "ok":
        rows = cp["chart"]["rows"]
        h.available = True
        h.n = cp["n"]
        h.items = list(cp["items"])
        h.colours = [GuideColour(hex=r["hex"], name=r["label"], share=r["value"]) for r in rows]
        h.value = sum(r["value"] for r in rows[:3])
    else:
        h.reason = cp["reason"]
    highlights.append(h)

    # Most alike pair and most distinctive piece (measured): the matrix the findings use.
    pair = GuideHighlight(
        key="similar_pair", kind="measured", finding="redundancy", available=False
    )
    dist = GuideHighlight(
        key="distinctive", kind="measured", finding="distinctiveness", available=False
    )
    if n >= e001c.MIN_N and by_key["distinctiveness"]["status"] == "ok":
        sv = sim.compute(specs, sim.DEFAULT_WEIGHTS)
        s_mat = np.asarray(sv["similarity"], dtype=np.float64)
        threshold = float(sv["threshold"]["value"])
        ids = [s.item_id for s in specs]
        best = max(
            ((i, j) for i in range(n) for j in range(i + 1, n)),
            key=lambda ij: (s_mat[ij], -ids[ij[0]], -ids[ij[1]]),
        )
        pair.available = True
        pair.n = n
        pair.items = [ids[best[0]], ids[best[1]]]
        pair.value = float(s_mat[best])
        pair.reference = threshold
        pair.flagged = bool(s_mat[best] >= threshold)
        masked = s_mat.copy()
        np.fill_diagonal(masked, -np.inf)
        nn = masked.max(axis=1)
        nn_idx = masked.argmax(axis=1)
        d = 1 - nn
        # The piece the finding names first (same matrix, same order).
        top = ids.index(int(by_key["distinctiveness"]["items"][0]))
        dist.available = True
        dist.n = n
        dist.items = [ids[top], ids[int(nn_idx[top])]]
        dist.value = float(d[top])
        dist.reference = float(np.median(d))
    else:
        pair.reason = dist.reason = by_key["distinctiveness"]["reason"] or too_few
    highlights.append(pair)
    highlights.append(dist)

    # Recurring colour (measured).
    h = GuideHighlight(
        key="recurring_colour", kind="measured", finding="ground_spread", available=False
    )
    if n >= e001c.MIN_N:
        grounds = [(s.item_id, tuple(s.palette[0][0])) for s in specs]
        groups = recurring_groups(grounds, sim.SHARED_DELTA_E00)  # type: ignore[arg-type]
        lab_of = dict(grounds)
        if groups:
            h.available = True
            h.n = n
            for g in groups:
                mean = np.mean([lab_of[i] for i in g], axis=0)
                name, _, _ = nearest_name(np.asarray(mean, dtype=np.float64))
                h.colours.append(GuideColour(hex=_hex(mean), name=name, share=len(g) / n, items=g))
            h.items = groups[0]
            h.value = len(groups[0]) / n
            h.reference = sim.SHARED_DELTA_E00
        else:
            h.reason = (
                f"no two print pieces share a ground colour (within {sim.SHARED_DELTA_E00:g} ΔE00)"
            )
    else:
        h.reason = too_few
    highlights.append(h)

    basis = sessions.basis_mix(session, [s.inputs for s in specs]) if specs else None
    return DiscoverOut(
        experiment_version=e001c.VERSION,
        snapshot_id=snap.id,
        pieces_total=len(items),
        print_pieces=sum(1 for f in fams if f and f != PrintFamily.NONE.value),
        partner_pieces=sum(1 for f in fams if f == PrintFamily.NONE.value),
        measured=n,
        min_n=e001c.MIN_N,
        needs_details=needs_details,
        waiting=waiting,
        basis_note=basis["note"] if basis else None,
        highlights=highlights,
        pieces=pieces,
    )
