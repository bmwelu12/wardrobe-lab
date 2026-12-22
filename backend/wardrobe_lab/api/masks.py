"""Background isolation routes: list versions, re-run, correct, choose, serve files."""

from __future__ import annotations

import numpy as np
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, status
from fastapi.responses import FileResponse, Response
from sqlalchemy import select

from wardrobe_lab.analysis import segmentation as seg
from wardrobe_lab.api.deps import SessionDep, StoreDep
from wardrobe_lab.api.items import PhotoParam, get_item_or_404, item_photo_or_404
from wardrobe_lab.api.schemas import (
    CurrentMask,
    MaskCorrection,
    MaskDetail,
    MaskEdit,
    MaskFiles,
    MaskOut,
    MaskQuality,
    PendingResult,
)
from wardrobe_lab.services import isolation, pipeline
from wardrobe_lab.storage.files import FileStore, MaskFileKind
from wardrobe_lab.storage.models import ItemMask, Photo

router = APIRouter(tags=["isolation"])


def mask_out(m: ItemMask) -> MaskOut:
    base = f"/api/items/{m.item_id}/masks/{m.version}/files"
    q = "" if m.photo.is_primary else f"?photo={m.photo_id}"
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
        confirmed_at=m.confirmed_at,
        files=None
        if m.status != "ok"
        else MaskFiles(
            mask=f"{base}/mask{q}",
            cutout=f"{base}/cutout{q}",
            cutout_thumb=f"{base}/cutout_thumb{q}",
        ),
    )


def mask_detail(m: ItemMask, store: FileStore) -> MaskDetail:
    polys: list[list[tuple[int, int]]] = []
    if m.status == "ok":
        polys = seg.outline(isolation.load_mask(store, m.photo, m.version))
    return MaskDetail(**mask_out(m).model_dump(), corrections=m.corrections, outline=polys)


def analyse_after(background: BackgroundTasks, request: Request, item_id: int) -> None:
    """A new current mask means new measurements: run them after responding."""
    background.add_task(
        pipeline.process_pending,
        request.app.state.session_factory,
        request.app.state.store,
        [item_id],
        confirm_auto=request.app.state.settings.confirm_auto_isolation,
    )


def get_mask_or_404(photo: Photo, version: int) -> ItemMask:
    m = next((m for m in photo.masks if m.version == version), None)
    if m is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no mask version {version}")
    return m


@router.get("/items/{item_id}/masks", response_model=list[MaskDetail])
def list_masks(
    session: SessionDep, store: StoreDep, item_id: int, photo: PhotoParam = None
) -> list[MaskDetail]:
    p = item_photo_or_404(get_item_or_404(session, item_id), photo)
    return [mask_detail(m, store) for m in p.masks]


@router.post("/items/{item_id}/masks/auto", response_model=MaskDetail)
def rerun_auto(
    session: SessionDep,
    store: StoreDep,
    request: Request,
    background: BackgroundTasks,
    item_id: int,
    photo: PhotoParam = None,
) -> MaskDetail:
    p = item_photo_or_404(get_item_or_404(session, item_id), photo)
    m = isolation.run_auto(session, store, p)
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
    photo: PhotoParam = None,
) -> MaskDetail:
    p = item_photo_or_404(get_item_or_404(session, item_id), photo)
    if body.rect is None and not body.strokes:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "draw a frame or at least one stroke"
        )
    rect = None if body.rect is None else seg.Rect(**body.rect.model_dump())
    strokes = [seg.Stroke(s.mode, s.width, s.points) for s in body.strokes]
    try:
        m = isolation.run_correction(
            session, store, p, base_version=body.base_version, rect=rect, strokes=strokes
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
    photo: PhotoParam = None,
) -> MaskDetail:
    p = item_photo_or_404(get_item_or_404(session, item_id), photo)
    try:
        m = isolation.set_current(session, p, body.version)
    except isolation.IsolationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    analyse_after(background, request, item_id)
    return mask_detail(m, store)


def _edit_error(exc: isolation.IsolationError) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))


@router.post(
    "/items/{item_id}/masks/edit/preview",
    response_class=Response,
    responses={200: {"content": {"image/png": {}}}},
)
def preview_edit(
    session: SessionDep, store: StoreDep, item_id: int, body: MaskEdit, photo: PhotoParam = None
) -> Response:
    """The mask the operations give, as a PNG (white = garment), without storing anything.
    Headers give the selected pixel count and share of the photo."""
    p = item_photo_or_404(get_item_or_404(session, item_id), photo)
    try:
        res, _ = isolation.preview_edit(store, p, body.base_version, body.ops)
    except isolation.IsolationError as exc:
        raise _edit_error(exc) from exc
    h, w = isolation.load_working(store, p)[0].shape[:2]
    mask = res.mask if res.mask is not None else np.zeros((h, w), np.uint8)
    return Response(
        isolation.mask_png(mask),
        media_type="image/png",
        headers={
            "Cache-Control": "no-store",
            "X-Mask-Pixels": str(res.stats["pixels"]),
            "X-Mask-Coverage": str(res.stats["coverage"]),
            "X-Mask-Duration-Ms": str(res.duration_ms),
        },
    )


@router.post("/items/{item_id}/masks/edit", response_model=MaskDetail)
def save_edit(
    session: SessionDep, store: StoreDep, item_id: int, body: MaskEdit, photo: PhotoParam = None
) -> MaskDetail:
    """Store the owner's edit as a new mask version. It becomes current, unconfirmed: it is
    measured only once confirmed."""
    p = item_photo_or_404(get_item_or_404(session, item_id), photo)
    try:
        m = isolation.run_edit(session, store, p, base_version=body.base_version, ops=body.ops)
    except isolation.IsolationError as exc:
        raise _edit_error(exc) from exc
    return mask_detail(m, store)


@router.put("/items/{item_id}/masks/{version}/confirmation", response_model=MaskDetail)
def confirm_mask(
    session: SessionDep,
    store: StoreDep,
    request: Request,
    background: BackgroundTasks,
    item_id: int,
    version: int,
    photo: PhotoParam = None,
) -> MaskDetail:
    """The owner confirms the mask holds the garment and nothing else. It becomes current
    and is measured; collection results then use those measurements."""
    p = item_photo_or_404(get_item_or_404(session, item_id), photo)
    get_mask_or_404(p, version)
    try:
        m = isolation.confirm(session, p, version)
    except isolation.IsolationError as exc:
        raise _edit_error(exc) from exc
    analyse_after(background, request, item_id)
    return mask_detail(m, store)


@router.delete("/items/{item_id}/masks/{version}/confirmation", response_model=MaskDetail)
def withdraw_confirmation(
    session: SessionDep, store: StoreDep, item_id: int, version: int, photo: PhotoParam = None
) -> MaskDetail:
    """Withdraw the confirmation: the mask's measurements stop counting in collection
    results until it is confirmed again. Nothing is deleted."""
    p = item_photo_or_404(get_item_or_404(session, item_id), photo)
    get_mask_or_404(p, version)
    m = isolation.unconfirm(session, p, version)
    return mask_detail(m, store)


@router.get(
    "/items/{item_id}/masks/{version}/files/{kind}",
    response_class=FileResponse,
    responses={200: {"content": {"image/png": {}}}},
)
def mask_file(
    session: SessionDep,
    store: StoreDep,
    item_id: int,
    version: int,
    kind: MaskFileKind,
    photo: PhotoParam = None,
) -> FileResponse:
    p = item_photo_or_404(get_item_or_404(session, item_id), photo)
    m = get_mask_or_404(p, version)
    path = store.mask_path(p, m.version, kind)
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
    """Queue automatic isolation for every photograph that has no mask yet."""
    ids = sorted(set(session.scalars(select(Photo.item_id).where(~Photo.masks.any()))))
    if ids:
        background.add_task(
            pipeline.process_pending,
            request.app.state.session_factory,
            request.app.state.store,
            ids,
            confirm_auto=request.app.state.settings.confirm_auto_isolation,
        )
    return PendingResult(queued=len(ids))
