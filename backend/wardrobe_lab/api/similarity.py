"""Similarity routes: the collection matrix, an item's nearest neighbours, a pair compared."""

from __future__ import annotations

from typing import Annotated, Any

import numpy as np
from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy.orm import Session

from wardrobe_lab.analysis.colour import nearest_name
from wardrobe_lab.api.deps import SessionDep
from wardrobe_lab.api.items import get_item_or_404
from wardrobe_lab.api.schemas import (
    BasisMix,
    ColourFlow,
    CompareOut,
    Neighbour,
    NeighboursOut,
    SimilarityExcluded,
    SimilarityFeature,
    SimilarityItem,
    SimilarityMap,
    SimilarityMethod,
    SimilarityOut,
    SimilarityPair,
    SimilarityThreshold,
    Swatch,
    TextureComparison,
)
from wardrobe_lab.services import sessions, views
from wardrobe_lab.services import similarity as sim
from wardrobe_lab.storage.models import AnalysisResult, CollectionSnapshot, Item

router = APIRouter(tags=["similarity"])

PaletteW = Annotated[float | None, Query(ge=0, description="palette weight (default 0.6)")]
TextureW = Annotated[float | None, Query(ge=0, description="texture weight (default 0.4)")]
MAP_METHOD = "principal coordinates (classical MDS) of 1 − similarity; deterministic, no seed"


def weights_or_422(palette: float | None, texture: float | None) -> dict[str, float]:
    raw = {k: v for k, v in (("palette", palette), ("texture", texture)) if v is not None}
    try:
        return sim.parse_weights(raw)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc


def snapshot_or_409(session: Session, weights: dict[str, float]) -> CollectionSnapshot:
    try:
        return sim.snapshot(session, weights)
    except ValueError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc


def _method() -> SimilarityMethod:
    return SimilarityMethod(
        features_version=sim.FEATURES_VERSION,
        similarity_version=sim.SIMILARITY_VERSION,
        shared_delta_e00=sim.SHARED_DELTA_E00,
    )


def item_out(session: Session, values: dict[str, Any], index: int) -> SimilarityItem:
    inputs = values["inputs"][index]
    item = session.get(Item, inputs["item"])
    colours = [int(c) for c in inputs.get("colours") or [inputs["colour"]]]
    colour = session.get(AnalysisResult, colours[0])
    cutout = None if colour is None else views.cutout_url(colour.photo, colour.mask.version)
    names: list[str | None] = []
    feats = values["features"][index]["palette"]
    if len(colours) == 1 and colour is not None and colour.summary:
        summary: dict[str, Any] = dict(colour.summary)
        names = [p.get("name") for p in summary.get("palette", [])]
    elif len(colours) > 1:
        # Pooled colours have new centres: name them from the same reference list.
        names = [nearest_name(np.array(p["lab"], np.float64))[0] for p in feats]
    palette = [
        Swatch(
            hex=p["hex"] or "#000000",
            share=p["share"],
            lab=p["lab"],
            name=names[k] if k < len(names) else None,
        )
        for k, p in enumerate(feats)
    ]
    rec = item.record if item is not None else None
    return SimilarityItem(
        item_id=inputs["item"],
        catalogue_number=inputs["item"],
        name=rec.name if rec else None,
        print_family=rec.print_family.value if rec and rec.print_family else None,
        colour_result=inputs["colour"],
        colour_results=colours,
        print_result=inputs["print"],
        texture_result=inputs["texture"],
        cutout=cutout,
        palette=palette,
    )


def _threshold(values: dict[str, Any], owner: float | None) -> SimilarityThreshold:
    auto = values["threshold"]
    return SimilarityThreshold(
        value=auto["value"] if owner is None else owner,
        rule="auto" if owner is None else "owner",
        auto=auto["value"],
        auto_rule=auto.get("rule", "fence"),
        auto_rule_text=sim.threshold_rule_text(auto),
        fence=auto.get("fence", auto["value"]),
        p95=auto.get("p95"),
        q1=auto["q1"],
        q3=auto["q3"],
        iqr=auto["iqr"],
    )


@router.get("/similarity", response_model=SimilarityOut)
def collection_similarity(
    session: SessionDep,
    palette: PaletteW = None,
    texture: TextureW = None,
    threshold: Annotated[
        float | None,
        Query(
            ge=0,
            le=1,
            description=(
                "near-duplicate threshold; default Q3 + 1.5 IQR, "
                "or the 95th percentile when that is 1 or more"
            ),
        ),
    ] = None,
) -> SimilarityOut:
    """The similarity matrix of every specimen with print measured, computed once per set of
    inputs and weights and stored as a snapshot."""
    weights = weights_or_422(palette, texture)
    specimens, excluded = sim.gather(session)
    excl = [SimilarityExcluded(**e, catalogue_number=e["item_id"]) for e in excluded]
    if len(specimens) < sim.MIN_N:
        return SimilarityOut(
            ready=False,
            n=len(specimens),
            min_n=sim.MIN_N,
            excluded=excl,
            method=_method(),
            weights=weights,
            formula=sim.formula(weights),
        )
    snap = snapshot_or_409(session, weights)
    v: dict[str, Any] = dict(snap.values)
    th = _threshold(v, threshold)
    return SimilarityOut(
        ready=True,
        n=len(v["item_ids"]),
        min_n=sim.MIN_N,
        excluded=excl,
        method=_method(),
        weights=v["weights"],
        formula=sim.formula(v["weights"]),
        snapshot_id=snap.id,
        created_at=snap.created_at,
        duration_ms=snap.duration_ms,
        items=[item_out(session, v, i) for i in range(len(v["item_ids"]))],
        order=v["order"],
        similarity=v["similarity"],
        palette_distance=v["palette_distance"],
        texture_distance=v["texture_distance"],
        norms=v["norms"],
        features=[
            SimilarityFeature(key=k, label=lab, unit=u, analyzer=a, **v["scaler"][k])
            for k, lab, u, a in sim.TEXTURE_FEATURES
        ],
        texture_z=[f["texture_z"] for f in v["features"]],
        threshold=th,
        near_duplicates=[SimilarityPair(**p) for p in sim.near_duplicates(v, th.value)],
        map=SimilarityMap(method=MAP_METHOD, **v["map"]),
        basis=BasisMix.model_validate(sessions.basis_mix(session, v["inputs"])),
    )


def _index_or_404(v: dict[str, Any], item_id: int, session: Session) -> int:
    if item_id not in v["item_ids"]:
        item = session.get(Item, item_id)
        reason = "not in the collection"
        if item is not None:
            got = sim.specimen_of(item)
            reason = got if isinstance(got, str) else "not in this snapshot"
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, f"No. {item_id:03d} has no similarity yet: {reason}"
        )
    return int(v["item_ids"].index(item_id))


@router.get("/items/{item_id}/neighbours", response_model=NeighboursOut)
def item_neighbours(
    session: SessionDep,
    item_id: int,
    k: Annotated[int, Query(ge=1, le=20)] = sim.NEIGHBOURS,
    palette: PaletteW = None,
    texture: TextureW = None,
) -> NeighboursOut:
    get_item_or_404(session, item_id)
    weights = weights_or_422(palette, texture)
    snap = snapshot_or_409(session, weights)
    v: dict[str, Any] = dict(snap.values)
    i = _index_or_404(v, item_id, session)
    return NeighboursOut(
        snapshot_id=snap.id,
        item_id=item_id,
        weights=v["weights"],
        n=len(v["item_ids"]),
        threshold=v["threshold"]["value"],
        threshold_rule=sim.threshold_rule_text(v["threshold"]),
        neighbours=[
            Neighbour(
                rank=rank,
                item=item_out(session, v, j),
                similarity=v["similarity"][i][j],
                palette_distance=v["palette_distance"][i][j],
                texture_distance=v["texture_distance"][i][j],
            )
            for rank, j in enumerate(sim.neighbours(v, item_id, k), start=1)
        ],
    )


def _rank(v: dict[str, Any], i: int, j: int) -> int:
    row = v["similarity"][i]
    ids = v["item_ids"]
    return 1 + sum(
        1 for m in range(len(ids)) if m not in (i, j) and (row[m], -ids[m]) > (row[j], -ids[j])
    )


@router.get("/similarity/compare", response_model=CompareOut)
def compare(
    session: SessionDep,
    a: int,
    b: int,
    palette: PaletteW = None,
    texture: TextureW = None,
) -> CompareOut:
    """Two specimens side by side: the palette flow, shared colours and texture features."""
    if a == b:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "choose two different specimens")
    weights = weights_or_422(palette, texture)
    snap = snapshot_or_409(session, weights)
    v: dict[str, Any] = dict(snap.values)
    i, j = _index_or_404(v, a, session), _index_or_404(v, b, session)
    fa, fb = v["features"][i], v["features"][j]
    _, flow, cost = sim.palette_emd(
        [(p["lab"], p["share"]) for p in fa["palette"]],
        [(p["lab"], p["share"]) for p in fb["palette"]],
    )
    flows = [
        ColourFlow(a=int(x), b=int(y), mass=float(flow[x, y]), delta_e00=float(cost[x, y]))
        for x in range(flow.shape[0])
        for y in range(flow.shape[1])
        if flow[x, y] > 1e-6
    ]
    norms = v["norms"]
    pd, td = v["palette_distance"][i][j], v["texture_distance"][i][j]
    return CompareOut(
        snapshot_id=snap.id,
        weights=v["weights"],
        formula=sim.formula(v["weights"]),
        a=item_out(session, v, i),
        b=item_out(session, v, j),
        similarity=v["similarity"][i][j],
        palette_distance=pd,
        palette_norm=pd / norms["palette_max"] if norms["palette_max"] else 0.0,
        texture_distance=td,
        texture_norm=td / norms["texture_max"] if norms["texture_max"] else 0.0,
        rank_of_b_for_a=_rank(v, i, j),
        rank_of_a_for_b=_rank(v, j, i),
        n=len(v["item_ids"]),
        threshold=v["threshold"]["value"],
        threshold_rule=sim.threshold_rule_text(v["threshold"]),
        near_duplicate=v["similarity"][i][j] >= v["threshold"]["value"],
        flows=sorted(flows, key=lambda f: -f.mass),
        shared=[ColourFlow(**f) for f in sim.shared_colours(flow, cost)],
        shared_delta_e00=sim.SHARED_DELTA_E00,
        texture=[
            TextureComparison(
                key=key,
                label=label,
                unit=unit,
                a=fa["texture"][key],
                b=fb["texture"][key],
                z_a=fa["texture_z"][key],
                z_b=fb["texture_z"][key],
            )
            for key, label, unit, _ in sim.TEXTURE_FEATURES
        ],
    )
