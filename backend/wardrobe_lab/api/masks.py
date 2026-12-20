"""Background isolation routes: list versions, re-run, correct, choose, serve files."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, status
from fastapi.responses import FileResponse
from sqlalchemy import select

from wardrobe_lab.analysis import segmentation as seg
from wardrobe_lab.api.deps import SessionDep, StoreDep
from wardrobe_lab.api.items import get_item_or_404
from wardrobe_lab.api.schemas import (
    CurrentMask,
    MaskCorrection,
    MaskDetail,
    MaskFiles,
    MaskOut,
    MaskQuality,
    PendingResult,
)
from wardrobe_lab.services import isolation, pipeline
from wardrobe_lab.storage.files import FileStore, MaskFileKind
from wardrobe_lab.storage.models import Item, ItemMask

router = APIRouter(tags=["isolation"])


def mask_out(m: ItemMask) -> MaskOut:
    base = f"/api/items/{m.item_id}/masks/{m.version}/files"
    return MaskOut(
        version=m.version,
        status=m.status,
        failure_reason=m.failure_reason,
        method=m.method,
        method_version=m.method_version,
        params=m.params,
        created_by=m.created_by,
        base_version=m.base_version,
        is_current=m.is_current,
        quality=None if m.quality is None else MaskQuality.model_validate(m.quality),
        duration_ms=m.duration_ms,
        created_at=m.created_at,
        files=None
        if m.status != "ok"
        else MaskFiles(
            mask=f"{base}/mask", cutout=f"{base}/cutout", cutout_thumb=f"{base}/cutout_thumb"
        ),
    )


def mask_detail(m: ItemMask, store: FileStore) -> MaskDetail:
    polys: list[list[tuple[int, int]]] = []
    if m.status == "ok":
        polys = seg.outline(isolation.load_mask(store, m.item_id, m.version))
    return MaskDetail(**mask_out(m).model_dump(), corrections=m.corrections, outline=polys)


def analyse_after(background: BackgroundTasks, request: Request, item_id: int) -> None:
    """A new current mask means new measurements: run them after responding."""
    background.add_task(
        pipeline.process_pending,
        request.app.state.session_factory,
        request.app.state.store,
        [item_id],
    )


def get_mask_or_404(item: Item, version: int) -> ItemMask:
    m = next((m for m in item.masks if m.version == version), None)
    if m is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no mask version {version}")
    return m


@router.get("/items/{item_id}/masks", response_model=list[MaskDetail])
def list_masks(session: SessionDep, store: StoreDep, item_id: int) -> list[MaskDetail]:
    item = get_item_or_404(session, item_id)
    return [mask_detail(m, store) for m in item.masks]


@router.post("/items/{item_id}/masks/auto", response_model=MaskDetail)
def rerun_auto(
    session: SessionDep,
    store: StoreDep,
    request: Request,
    background: BackgroundTasks,
    item_id: int,
) -> MaskDetail:
    item = get_item_or_404(session, item_id)
    m = isolation.run_auto(session, store, item)
    analyse_after(background, request, item_id)
    return mask_detail(m, store)


@router.post("/items/{item_id}/masks", response_model=MaskDetail)
def correct_mask(
    session: SessionDep,
    store: StoreDep,
    request: Request,
    background: BackgroundTasks,
    item_id: int,
    body: MaskCorrection,
) -> MaskDetail:
    item = get_item_or_404(session, item_id)
    if body.rect is None and not body.strokes:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "draw a frame or at least one stroke"
        )
    rect = None if body.rect is None else seg.Rect(**body.rect.model_dump())
    strokes = [seg.Stroke(s.mode, s.width, s.points) for s in body.strokes]
    try:
        m = isolation.run_correction(
            session, store, item, base_version=body.base_version, rect=rect, strokes=strokes
        )
    except isolation.IsolationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    analyse_after(background, request, item_id)
    return mask_detail(m, store)


@router.put("/items/{item_id}/masks/current", response_model=MaskDetail)
def choose_mask(
    session: SessionDep,
    store: StoreDep,
    request: Request,
    background: BackgroundTasks,
    item_id: int,
    body: CurrentMask,
) -> MaskDetail:
    item = get_item_or_404(session, item_id)
    try:
        m = isolation.set_current(session, item, body.version)
    except isolation.IsolationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    analyse_after(background, request, item_id)
    return mask_detail(m, store)


@router.get(
    "/items/{item_id}/masks/{version}/files/{kind}",
    response_class=FileResponse,
    responses={200: {"content": {"image/png": {}}}},
)
def mask_file(
    session: SessionDep, store: StoreDep, item_id: int, version: int, kind: MaskFileKind
) -> FileResponse:
    item = get_item_or_404(session, item_id)
    m = get_mask_or_404(item, version)
    path = store.mask_path(item_id, m.version, kind)
    if m.status != "ok" or not path.is_file():
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, f"mask version {version} has no {kind.value}"
        )
    # Mask files never change once written, so they can be cached.
    return FileResponse(
        path, media_type="image/png", headers={"Cache-Control": "private, max-age=86400, immutable"}
    )


@router.post("/isolation/pending", response_model=PendingResult)
def isolate_pending(
    session: SessionDep, request: Request, background: BackgroundTasks
) -> PendingResult:
    """Queue automatic isolation for every item that has no mask yet."""
    ids = list(session.scalars(select(Item.id).where(~Item.masks.any())))
    if ids:
        background.add_task(
            pipeline.process_pending,
            request.app.state.session_factory,
            request.app.state.store,
            ids,
        )
    return PendingResult(queued=len(ids))
