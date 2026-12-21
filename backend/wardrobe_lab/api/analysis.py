"""Measurement routes: colour and print results, the collection print index, result files,
methods, pending analysis."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select

from wardrobe_lab.analysis.methods import methods
from wardrobe_lab.api.deps import SessionDep, SettingsDep, StoreDep
from wardrobe_lab.api.items import PhotoParam, get_item_or_404, item_photo_or_404, print_summary
from wardrobe_lab.api.schemas import (
    Basis,
    ColourFiles,
    ColourResult,
    ColourRun,
    ColourValues,
    IndexRow,
    MethodOut,
    PendingResult,
    PrintFiles,
    PrintIndex,
    PrintResult,
    PrintStructureOut,
    PrintValues,
    ResultProvenance,
    TextureOut,
    TextureValues,
)
from wardrobe_lab.services import collection, pipeline, sessions, views
from wardrobe_lab.storage.models import (
    AnalysisResult,
    CollectionSnapshot,
    Item,
    ItemMask,
    OutfitRun,
    Photo,
    SessionCard,
)

router = APIRouter(tags=["analysis"])
COLOUR = "colour.kmeans_lab"
STRUCTURE = "print.structure"
TEXTURE = "texture.glcm_fft"


def provenance(r: AnalysisResult) -> ResultProvenance:
    return ResultProvenance(
        analyzer=r.analyzer,
        version=r.version,
        params=r.params,
        params_hash=r.params_hash,
        overrides=r.overrides,
        input_hash=r.input_hash,
        mask_version=r.mask.version,
        basis=Basis.model_validate(sessions.basis(r.correction)),
        duration_ms=r.duration_ms,
        created_at=r.created_at,
    )


def _file(r: AnalysisResult | None, name: str) -> str | None:
    if r is None or name not in r.artefacts:
        return None
    return f"/api/items/{r.item_id}/results/{r.id}/files/{name}"


def _inputs(r: AnalysisResult) -> dict[str, int]:
    raw = (r.summary or {}).get("inputs")
    return {str(k): int(v) for k, v in raw.items()} if isinstance(raw, dict) else {}


def _common(r: AnalysisResult) -> dict[str, Any]:
    return {
        "id": r.id,
        "status": "ok" if r.status == "ok" else "failed",
        "failure_reason": r.failure_reason,
        "is_current": r.is_current,
        "provenance": provenance(r),
        "inputs": _inputs(r),
    }


@router.get("/items/{item_id}/print", response_model=PrintResult)
def get_print(session: SessionDep, item_id: int, photo: PhotoParam = None) -> PrintResult:
    """Print structure and texture of a photograph's current mask. 404 until both exist."""
    p = item_photo_or_404(get_item_or_404(session, item_id), photo)
    if print_summary(p).state in ("waiting", "pending"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "print not measured yet for this mask")
    s = p.current_result(STRUCTURE)
    t = p.current_result(TEXTURE)
    return PrintResult(
        structure=None
        if s is None
        else PrintStructureOut(
            **_common(s),
            values=None if s.values is None else PrintValues.model_validate(s.values),
        ),
        texture=None
        if t is None
        else TextureOut(
            **_common(t),
            values=None if t.values is None else TextureValues.model_validate(t.values),
        ),
        files=PrintFiles(
            edges=_file(s, "edges"),
            print_layer=_file(s, "print_layer"),
            spectrum=_file(t, "spectrum"),
        ),
    )


@router.get("/collection/print", response_model=PrintIndex)
def collection_print(
    session: SessionDep,
    weights: Annotated[
        list[str] | None,
        Query(description="metric:weight pairs, e.g. edge_density:2; missing metrics weigh 1"),
    ] = None,
) -> PrintIndex:
    """Every specimen's print metrics, their z-scores and the Print Intensity Index. Each
    specimen's metrics come from its print photograph (services/views.py)."""
    parsed: dict[str, float] = {}
    for pair in weights or []:
        key, _, value = pair.partition(":")
        try:
            parsed[key] = float(value)
        except ValueError:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, f"bad weight {pair!r}"
            ) from None
    items = sorted(session.scalars(select(Item)).unique().all(), key=lambda i: i.catalogue_number)
    summaries = {i.id: print_summary(views.structure_photo(i)) for i in items}
    rows = [
        collection.Row(
            item_id=i.id,
            values={
                k: getattr(summaries[i.id], k) if summaries[i.id].state == "ok" else None
                for k in collection.METRIC_KEYS
            },
        )
        for i in items
    ]
    try:
        out = collection.index(rows, parsed)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    by_id = {i.id: i for i in items}
    return PrintIndex(
        weights=out["weights"],
        metrics=out["metrics"],
        n=out["n"],
        min_n=out["min_n"],
        formula=out["formula"],
        rows=[
            IndexRow(
                **row,
                catalogue_number=by_id[row["item_id"]].catalogue_number,
                name=by_id[row["item_id"]].record.name,
                print_family=by_id[row["item_id"]].record.print_family,
            )
            for row in out["rows"]
        ],
    )


def colour_out(r: AnalysisResult) -> ColourResult:
    return ColourResult(
        id=r.id,
        status="ok" if r.status == "ok" else "failed",
        failure_reason=r.failure_reason,
        is_current=r.is_current,
        provenance=provenance(r),
        values=None if r.values is None else ColourValues.model_validate(r.values),
        files=ColourFiles(labels=f"/api/items/{r.item_id}/results/{r.id}/files/labels")
        if "labels" in r.artefacts
        else None,
    )


@router.get("/items/{item_id}/colour", response_model=ColourResult)
def get_colour(session: SessionDep, item_id: int, photo: PhotoParam = None) -> ColourResult:
    p = item_photo_or_404(get_item_or_404(session, item_id), photo)
    r = p.current_result(COLOUR)
    mask = p.current_mask
    if r is None or mask is None or r.mask_id != mask.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "colour not measured yet for this mask")
    return colour_out(r)


@router.post("/items/{item_id}/colour", response_model=ColourResult)
def run_colour(
    session: SessionDep,
    store: StoreDep,
    item_id: int,
    body: ColourRun,
    photo: PhotoParam = None,
) -> ColourResult:
    """Measure a photograph's colour now, with the owner's k or automatic k. Reuses a stored
    result when nothing changed."""
    p = item_photo_or_404(get_item_or_404(session, item_id), photo)
    try:
        results = pipeline.analyse_photo(
            session,
            store,
            p,
            names=[COLOUR],
            overrides={COLOUR: None if body.k is None else {"k": body.k}},
        )
    except pipeline.AnalysisError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    # Analyzers that depend on colour (print structure) were re-run too.
    return colour_out(next(r for r in results if r.analyzer == COLOUR))


@router.get(
    "/items/{item_id}/results/{result_id}/files/{name}",
    response_class=FileResponse,
    responses={200: {"content": {"image/png": {}}}},
)
def result_file(
    session: SessionDep, store: StoreDep, item_id: int, result_id: int, name: str
) -> FileResponse:
    r = session.get(AnalysisResult, result_id)
    if r is None or r.item_id != item_id or name not in r.artefacts:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no file {name!r} for this result")
    return FileResponse(
        store.artefact_path(item_id, result_id, name),
        media_type="image/png",
        headers={"Cache-Control": "private, max-age=86400, immutable"},
    )


@router.get("/methods", response_model=list[MethodOut])
def list_methods(session: SessionDep, settings: SettingsDep) -> list[MethodOut]:
    runs: dict[str, tuple[int, object]] = {
        name: (n, last)
        for name, n, last in session.execute(
            select(
                AnalysisResult.analyzer,
                func.count(AnalysisResult.id),
                func.max(AnalysisResult.created_at),
            ).group_by(AnalysisResult.analyzer)
        )
    }
    photos = session.execute(select(func.count(Photo.id), func.max(Photo.created_at))).one()
    runs["normalise"] = (photos[0], photos[1])
    for method, count, last in session.execute(
        select(ItemMask.method, func.count(ItemMask.id), func.max(ItemMask.created_at)).group_by(
            ItemMask.method
        )
    ):
        runs[method] = (count, last)
    cards = session.execute(
        select(func.count(SessionCard.id), func.max(SessionCard.created_at))
    ).one()
    runs["colour.correction"] = (cards[0], cards[1])
    for method, count, last in session.execute(
        select(
            CollectionSnapshot.method,
            func.count(CollectionSnapshot.id),
            func.max(CollectionSnapshot.created_at),
        ).group_by(CollectionSnapshot.method)
    ):
        name = "similarity" if method == "similarity" else f"experiment.{method}"
        runs[name] = (count, last)
    outfit_runs = session.execute(
        select(func.count(OutfitRun.id), func.max(OutfitRun.created_at))
    ).one()
    runs["styling.rules"] = (outfit_runs[0], outfit_runs[1])
    return [
        MethodOut(
            name=m.name,
            version=m.version,
            stage=m.stage,
            summary=m.summary,
            params=m.params,
            limitations=list(m.limitations),
            runs=int(runs.get(m.name, (0, None))[0]),
            last_run=runs.get(m.name, (0, None))[1],
        )
        for m in methods(settings.working_long_side)
    ]


@router.post("/analysis/pending", response_model=PendingResult)
def analyse_pending(
    session: SessionDep, request: Request, background: BackgroundTasks
) -> PendingResult:
    """Queue isolation and analysis for every photograph that is missing either."""
    photos = session.scalars(select(Photo)).unique().all()
    ids = sorted(
        {p.item_id for p in photos if p.current_mask is None or pipeline.needs_analysis(p)}
    )
    if ids:
        background.add_task(
            pipeline.process_pending,
            request.app.state.session_factory,
            request.app.state.store,
            ids,
            confirm_auto=request.app.state.settings.confirm_auto_isolation,
        )
    return PendingResult(queued=len(ids))
