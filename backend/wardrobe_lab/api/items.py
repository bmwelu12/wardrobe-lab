"""Collection routes: upload, list, read, update, delete, serve images."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import (
    APIRouter,
    BackgroundTasks,
    File,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select

from wardrobe_lab.api.deps import SessionDep, SettingsDep, StoreDep
from wardrobe_lab.api.schemas import (
    ColourSummary,
    DuplicateOut,
    Isolation,
    ItemAnalysis,
    ItemFiles,
    ItemOut,
    ItemProvenance,
    ItemSession,
    PaletteEntry,
    PrintSummary,
    RecordOut,
    RecordUpdate,
    RejectedOut,
    UploadResult,
    Vocabulary,
)
from wardrobe_lab.services import isolation, pipeline
from wardrobe_lab.services.ingest import Created, Duplicate, ingest
from wardrobe_lab.storage.files import SERVED_FILES, FileKind
from wardrobe_lab.storage.models import Item, ItemRecord
from wardrobe_lab.vocab import CATEGORY_SUGGESTIONS, ItemType, PrintFamily

router = APIRouter(tags=["items"])


def isolation_summary(item: Item) -> Isolation:
    from wardrobe_lab.api.masks import mask_out  # local: masks imports this module

    current = item.current_mask
    review = isolation.review_state(item)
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


def colour_summary(item: Item) -> ColourSummary:
    mask = item.current_mask
    if mask is None or mask.status != "ok" or mask.confirmed_at is None:
        return ColourSummary(state="waiting")
    r = item.current_result("colour.kmeans_lab")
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


def print_summary(item: Item) -> PrintSummary:
    mask = item.current_mask
    colour = item.current_result("colour.kmeans_lab")
    if (
        mask is None
        or mask.status != "ok"
        or mask.confirmed_at is None
        or colour is None
        or colour.mask_id != mask.id
    ):
        return PrintSummary(state="waiting")
    s = item.current_result("print.structure")
    t = item.current_result("texture.glcm_fft")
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


def to_out(item: Item) -> ItemOut:
    base = f"/api/items/{item.id}/files"
    return ItemOut(
        id=item.id,
        catalogue_number=item.catalogue_number,
        created_at=item.created_at,
        captured_on=item.captured_on,
        session=None
        if item.photo_session is None
        else ItemSession(
            id=item.photo_session.id,
            name=item.photo_session.name,
            corrected=item.current_card is not None,
        ),
        record=RecordOut.model_validate(item.record),
        provenance=ItemProvenance.model_validate(item, from_attributes=True),
        files=ItemFiles(working=f"{base}/working", thumb=f"{base}/thumb"),
        isolation=isolation_summary(item),
        analysis=ItemAnalysis(colour=colour_summary(item), print=print_summary(item)),
    )


def get_item_or_404(session: SessionDep, item_id: int) -> Item:
    item = session.get(Item, item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no specimen with id {item_id}")
    return item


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
                func.lower(Item.original_filename).like(pattern),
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
def get_file(session: SessionDep, store: StoreDep, item_id: int, kind: FileKind) -> FileResponse:
    get_item_or_404(session, item_id)
    path = store.served_path(item_id, kind)
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{kind.value} image missing on disk")
    _, media_type = SERVED_FILES[kind]
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": "private, no-cache"})
