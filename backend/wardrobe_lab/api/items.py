"""Collection routes: upload, list, read, update, delete, serve images."""

from __future__ import annotations

from typing import Annotated, Any, Literal

import numpy as np
from fastapi import (
    APIRouter,
    BackgroundTasks,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select

from wardrobe_lab.analysis.colour import nearest_name
from wardrobe_lab.api.deps import SessionDep, SettingsDep, StoreDep
from wardrobe_lab.api.schemas import (
    ColourSummary,
    DuplicateOut,
    Isolation,
    ItemAggregate,
    ItemAnalysis,
    ItemFiles,
    ItemOut,
    ItemProvenance,
    ItemReview,
    ItemSession,
    PaletteEntry,
    PhotoOut,
    PhotoUpdate,
    PrintSummary,
    RecordOut,
    RecordUpdate,
    RejectedOut,
    UploadResult,
    Vocabulary,
)
from wardrobe_lab.services import isolation, pipeline, similarity, views
from wardrobe_lab.services.ingest import Created, Duplicate, ingest
from wardrobe_lab.storage.files import SERVED_FILES, FileKind
from wardrobe_lab.storage.models import Item, ItemRecord, Photo
from wardrobe_lab.vocab import CATEGORY_SUGGESTIONS, ItemType, PrintFamily

router = APIRouter(tags=["items"])


def isolation_summary(photo: Photo) -> Isolation:
    from wardrobe_lab.api.masks import mask_out  # local: masks imports this module

    current = photo.current_mask
    review = isolation.review_state(photo)
    note = isolation.REVIEW_NOTES[review]
    if current is None:
        return Isolation(
            state="pending",
            review=review,
            review_note=note,
            current=None,
        )
    return Isolation(
        state="ok" if current.status == "ok" else "failed",
        review=review,
        review_note=note,
        current=mask_out(current),
    )


def colour_summary(photo: Photo) -> ColourSummary:
    mask = photo.current_mask
    if mask is None or mask.status != "ok" or mask.confirmed_at is None:
        return ColourSummary(state="waiting")
    r = photo.current_result("colour.kmeans_lab")
    if r is None or r.mask_id != mask.id:
        return ColourSummary(state="pending")
    if r.status != "ok" or r.summary is None:
        return ColourSummary(state="failed", result_id=r.id, failure_reason=r.failure_reason)
    summary: dict[str, Any] = dict(r.summary)
    return ColourSummary(
        state="ok",
        result_id=r.id,
        k=summary["k"],
        palette=[PaletteEntry.model_validate(e) for e in summary["palette"]],
    )


PRINT_KEYS = (
    "edge_density",
    "motif_count",
    "motif_density",
    "motif_area_median",
    "contrast_rms",
    "michelson",
    "entropy_bits",
    "glcm_contrast",
    "glcm_homogeneity",
    "high_freq_rms",
    "high_freq_share",
    "period_px",
)


def print_summary(photo: Photo) -> PrintSummary:
    mask = photo.current_mask
    colour = photo.current_result("colour.kmeans_lab")
    if (
        mask is None
        or mask.status != "ok"
        or mask.confirmed_at is None
        or colour is None
        or colour.mask_id != mask.id
    ):
        return PrintSummary(state="waiting")
    s = photo.current_result("print.structure")
    t = photo.current_result("texture.glcm_fft")
    ids = {"structure_id": s.id if s else None, "texture_id": t.id if t else None}
    current = [
        r is not None
        and r.mask_id == mask.id
        and (
            r.analyzer != "print.structure"
            or (r.summary or {}).get("inputs") == {colour.analyzer: colour.id}
        )
        for r in (s, t)
    ]
    failed = [r for r in (s, t) if r is not None and r.status != "ok" and r.mask_id == mask.id]
    if failed:
        return PrintSummary(state="failed", failure_reason=failed[0].failure_reason, **ids)
    if not all(current):
        return PrintSummary(state="pending", **ids)
    merged: dict[str, Any] = {**(s.summary or {}), **(t.summary or {})}  # type: ignore[union-attr]
    return PrintSummary(state="ok", **ids, **{k: merged.get(k) for k in PRINT_KEYS})


def photo_out(photo: Photo) -> PhotoOut:
    base = f"/api/items/{photo.item_id}/files"
    q = "" if photo.is_primary else f"?photo={photo.id}"
    ps = photo.photo_session
    return PhotoOut(
        id=photo.id,
        kind=photo.kind,
        is_primary=photo.is_primary,
        created_at=photo.created_at,
        captured_on=photo.captured_on,
        session=None
        if ps is None
        else ItemSession(id=ps.id, name=ps.name, corrected=photo.current_card is not None),
        provenance=ItemProvenance.model_validate(photo, from_attributes=True),
        files=ItemFiles(working=f"{base}/working{q}", thumb=f"{base}/thumb{q}"),
        isolation=isolation_summary(photo),
        analysis=ItemAnalysis(colour=colour_summary(photo), print=print_summary(photo)),
    )


# Most in need of the owner first: the item-level review shows the first that applies.
REVIEW_ORDER = (
    "awaiting_isolation",
    "needs_review",
    "manually_corrected",
    "reanalysis_required",
    "confirmed",
    "analysis_complete",
)
TO_REVIEW = {"awaiting_isolation", "needs_review", "manually_corrected"}


def review_out(photos: list[PhotoOut]) -> ItemReview:
    worst = min(photos, key=lambda p: REVIEW_ORDER.index(p.isolation.review))
    return ItemReview(
        state=worst.isolation.review,
        photo_id=worst.id,
        photos_to_review=sum(p.isolation.review in TO_REVIEW for p in photos),
    )


def aggregate_out(item: Item) -> ItemAggregate:
    colour_ids = [p.id for p in views.colour_photos(item)]
    print_id = views.structure_photo(item).id
    got = similarity.specimen_of(item)
    if isinstance(got, str):
        return ItemAggregate(
            rule=views.RULE,
            state="waiting",
            reason=got,
            colour_photo_ids=colour_ids,
            print_photo_id=print_id,
        )
    palette = []
    for (lab, share), hx in zip(got.palette, got.hexes, strict=True):
        name = nearest_name(np.array(lab, np.float64))[0]
        palette.append(PaletteEntry(hex=hx, share=round(share, 4), name=name))
    return ItemAggregate(
        rule=views.RULE,
        state="ok",
        colour_photo_ids=colour_ids,
        print_photo_id=print_id,
        palette=palette,
    )


def to_out(item: Item) -> ItemOut:
    primary = item.primary_photo
    photos = [photo_out(p) for p in [primary, *(p for p in item.photos if p is not primary)]]
    first = photos[0]
    return ItemOut(
        id=item.id,
        catalogue_number=item.catalogue_number,
        created_at=item.created_at,
        primary_photo_id=primary.id,
        captured_on=first.captured_on,
        session=first.session,
        record=RecordOut.model_validate(item.record),
        provenance=first.provenance,
        files=first.files,
        isolation=first.isolation,
        analysis=first.analysis,
        photos=photos,
        review=review_out(photos),
        aggregate=aggregate_out(item),
    )


def get_item_or_404(session: SessionDep, item_id: int) -> Item:
    item = session.get(Item, item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no specimen with id {item_id}")
    return item


def get_photo_or_404(session: SessionDep, photo_id: int) -> Photo:
    photo = session.get(Photo, photo_id)
    if photo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no photograph with id {photo_id}")
    return photo


# `?photo=<id>` on an item route picks one of its photographs; without it, the primary one.
PhotoParam = Annotated[int | None, Query(description="Photograph id; default: the primary")]


def item_photo_or_404(item: Item, photo_id: int | None) -> Photo:
    photo = item.photo(photo_id)
    if photo is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, f"specimen {item.id} has no photograph {photo_id}"
        )
    return photo


@router.get("/vocabulary", response_model=Vocabulary)
def vocabulary() -> Vocabulary:
    return Vocabulary(
        types=list(ItemType),
        print_families=list(PrintFamily),
        category_suggestions=CATEGORY_SUGGESTIONS,
    )


@router.post("/items", response_model=UploadResult)
async def upload_items(
    session: SessionDep,
    store: StoreDep,
    settings: SettingsDep,
    request: Request,
    background: BackgroundTasks,
    files: Annotated[list[UploadFile], File(description="One or more photographs")],
) -> UploadResult:
    result = UploadResult(created=[], duplicates=[], rejected=[])
    for upload in files:
        data = await upload.read(settings.max_upload_bytes + 1)
        if len(data) > settings.max_upload_bytes:
            limit_mb = settings.max_upload_bytes // 1_000_000
            result.rejected.append(
                RejectedOut(
                    filename=upload.filename or "upload", reason=f"larger than {limit_mb} MB"
                )
            )
            continue
        outcome = ingest(
            session, store, upload.filename, data, long_side=settings.working_long_side
        )
        if isinstance(outcome, Created):
            result.created.append(to_out(outcome.item))
        elif isinstance(outcome, Duplicate):
            result.duplicates.append(
                DuplicateOut(
                    filename=outcome.filename,
                    existing_id=outcome.existing.id,
                    catalogue_number=outcome.existing.catalogue_number,
                )
            )
        else:
            result.rejected.append(RejectedOut(filename=outcome.filename, reason=outcome.reason))
    if result.created:
        # Isolation and colour analysis take a few seconds per photo; run them after
        # responding.
        background.add_task(
            pipeline.process_pending,
            request.app.state.session_factory,
            store,
            [c.id for c in result.created],
            confirm_auto=request.app.state.settings.confirm_auto_isolation,
        )
    return result


@router.get("/items", response_model=list[ItemOut])
def list_items(
    session: SessionDep,
    type: ItemType | None = None,
    print_family: PrintFamily | None = None,
    category: str | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> list[ItemOut]:
    stmt = select(Item).join(Item.record).order_by(Item.id)
    if type is not None:
        stmt = stmt.where(ItemRecord.type == type)
    if print_family is not None:
        stmt = stmt.where(ItemRecord.print_family == print_family)
    if category:
        stmt = stmt.where(func.lower(ItemRecord.category) == category.strip().lower())
    if q and q.strip():
        pattern = f"%{q.strip().lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(ItemRecord.name).like(pattern),
                func.lower(ItemRecord.brand).like(pattern),
                func.lower(ItemRecord.category).like(pattern),
                func.lower(ItemRecord.notes).like(pattern),
                Item.photos.any(func.lower(Photo.original_filename).like(pattern)),
            )
        )
    return [to_out(i) for i in session.scalars(stmt).unique()]


@router.get("/items/{item_id}", response_model=ItemOut)
def get_item(session: SessionDep, item_id: int) -> ItemOut:
    return to_out(get_item_or_404(session, item_id))


@router.patch("/items/{item_id}", response_model=ItemOut)
def update_record(session: SessionDep, item_id: int, update: RecordUpdate) -> ItemOut:
    item = get_item_or_404(session, item_id)
    for field in update.model_fields_set:
        setattr(item.record, field, getattr(update, field))
    session.commit()
    session.refresh(item)
    return to_out(item)


@router.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(session: SessionDep, store: StoreDep, item_id: int) -> Response:
    """Delete a specimen and every photograph of it."""
    item = get_item_or_404(session, item_id)
    session.delete(item)
    session.commit()
    store.delete_item(item_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/items/{item_id}/files/{kind}",
    response_class=FileResponse,
    responses={200: {"content": {"image/png": {}, "image/jpeg": {}}}},
)
def get_file(
    session: SessionDep, store: StoreDep, item_id: int, kind: FileKind, photo: PhotoParam = None
) -> FileResponse:
    p = item_photo_or_404(get_item_or_404(session, item_id), photo)
    path = store.served_path(p, kind)
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{kind.value} image missing on disk")
    _, media_type = SERVED_FILES[kind]
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": "private, no-cache"})


@router.post("/items/{item_id}/photos", response_model=ItemOut, status_code=status.HTTP_201_CREATED)
async def add_photo(
    item_id: int,
    session: SessionDep,
    store: StoreDep,
    settings: SettingsDep,
    request: Request,
    background: BackgroundTasks,
    file: Annotated[UploadFile, File(description="Another photograph of this specimen")],
    kind: Annotated[Literal["front", "back", "detail"], Form()] = "detail",
) -> ItemOut:
    """Add a photograph of the same piece: its back, or a close detail of the print. It is
    isolated and measured on its own; the specimen's aggregate uses it by its kind."""
    item = get_item_or_404(session, item_id)
    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "file too large")
    outcome = ingest(
        session,
        store,
        file.filename,
        data,
        long_side=settings.working_long_side,
        add_to=item,
        kind=kind,
    )
    if isinstance(outcome, Duplicate):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"this file is already a photograph of No. {outcome.existing.catalogue_number:03d}",
        )
    if not isinstance(outcome, Created):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, outcome.reason)
    background.add_task(
        pipeline.process_pending,
        request.app.state.session_factory,
        store,
        [item.id],
        confirm_auto=settings.confirm_auto_isolation,
    )
    session.refresh(item)
    return to_out(item)


@router.patch("/photos/{photo_id}", response_model=ItemOut)
def update_photo(photo_id: int, body: PhotoUpdate, session: SessionDep) -> ItemOut:
    """Change a photograph's kind (recorded by the owner) or make it the primary one."""
    photo = get_photo_or_404(session, photo_id)
    if body.kind is not None:
        photo.kind = body.kind
    if body.is_primary:
        for p in photo.item.photos:
            p.is_primary = p is photo
    session.commit()
    item = photo.item
    session.refresh(item)
    return to_out(item)


@router.delete("/photos/{photo_id}", response_model=ItemOut)
def delete_photo(photo_id: int, session: SessionDep, store: StoreDep) -> ItemOut:
    """Remove one photograph and what was measured on it. A specimen keeps at least one
    photograph: delete the specimen instead. Removing the primary one makes the oldest
    remaining photograph primary."""
    photo = get_photo_or_404(session, photo_id)
    item = photo.item
    if len(item.photos) == 1:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "this is the specimen's only photograph; delete the specimen instead",
        )
    result_ids = [r.id for r in photo.results]
    if photo.is_primary:
        rest = [p for p in item.photos if p is not photo]
        rest[0].is_primary = True
    item.photos.remove(photo)
    session.delete(photo)
    session.commit()
    store.delete_photo(photo, result_ids)
    session.refresh(item)
    return to_out(item)
