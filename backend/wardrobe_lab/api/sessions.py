"""Photo sessions and grey cards (services/sessions.py)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, Request, UploadFile
from fastapi import status as http
from fastapi.responses import FileResponse
from sqlalchemy import select

from wardrobe_lab.analysis import correction
from wardrobe_lab.api.deps import SessionDep, SettingsDep, StoreDep
from wardrobe_lab.api.items import (
    PhotoParam,
    get_item_or_404,
    get_photo_or_404,
    item_photo_or_404,
)
from wardrobe_lab.api.schemas import (
    CardFromPhoto,
    CardOut,
    CardRect,
    CardValues,
    PhotoRef,
    SessionCreate,
    SessionOut,
    SessionSuggestions,
    SessionUpdate,
)
from wardrobe_lab.services import pipeline, sessions
from wardrobe_lab.storage.models import PhotoSession, SessionCard

router = APIRouter(tags=["sessions"])


def card_out(c: SessionCard) -> CardOut:
    return CardOut(
        id=c.id,
        version=c.version,
        source=c.source,
        source_item_id=c.source_item_id,
        source_photo_id=c.source_photo_id,
        rect=CardRect.model_validate(c.rect),
        method=c.method,
        method_version=c.method_version,
        params=c.params,
        status=c.status,
        refusal_reason=c.refusal_reason,
        values=None if c.values is None else CardValues.model_validate(c.values),
        is_current=c.is_current,
        created_at=c.created_at,
        file=f"/api/sessions/{c.session_id}/cards/{c.version}/file",
    )


def session_out(ps: PhotoSession) -> SessionOut:
    cur = ps.current_card
    return SessionOut(
        id=ps.id,
        name=ps.name,
        notes=ps.notes,
        created_at=ps.created_at,
        photos=[PhotoRef.model_validate(sessions.photo_ref(p)) for p in ps.photos],
        item_ids=sorted({p.item_id for p in ps.photos}),
        current_card=None if cur is None else card_out(cur),
        cards=[card_out(c) for c in sorted(ps.cards, key=lambda c: c.version)],
    )


def get_or_404(db: SessionDep, session_id: int) -> PhotoSession:
    ps = db.get(PhotoSession, session_id)
    if ps is None:
        raise HTTPException(http.HTTP_404_NOT_FOUND, f"no session {session_id}")
    return ps


def measure_after(background: BackgroundTasks, request: Request, item_ids: list[int]) -> None:
    """A changed session or card changes the image measured: measure again after responding."""
    if item_ids:
        background.add_task(
            pipeline.process_pending,
            request.app.state.session_factory,
            request.app.state.store,
            item_ids,
            confirm_auto=request.app.state.settings.confirm_auto_isolation,
        )


def bad(exc: ValueError) -> HTTPException:
    return HTTPException(http.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(db: SessionDep) -> list[SessionOut]:
    return [session_out(ps) for ps in db.scalars(select(PhotoSession).order_by(PhotoSession.id))]


@router.get("/sessions/suggestions", response_model=SessionSuggestions)
def suggestions(db: SessionDep, store: StoreDep) -> SessionSuggestions:
    return SessionSuggestions.model_validate(sessions.suggestions(db, store))


@router.post("/sessions", response_model=SessionOut, status_code=http.HTTP_201_CREATED)
def create_session(
    body: SessionCreate, db: SessionDep, background: BackgroundTasks, request: Request
) -> SessionOut:
    try:
        ps = sessions.create(db, body.name, body.photo_ids, body.notes)
    except sessions.SessionError as exc:
        raise bad(exc) from exc
    measure_after(background, request, sorted({p.item_id for p in ps.photos}))
    return session_out(ps)


@router.get("/sessions/{session_id}", response_model=SessionOut)
def get_session(session_id: int, db: SessionDep) -> SessionOut:
    return session_out(get_or_404(db, session_id))


@router.patch("/sessions/{session_id}", response_model=SessionOut)
def update_session(
    session_id: int,
    body: SessionUpdate,
    db: SessionDep,
    background: BackgroundTasks,
    request: Request,
) -> SessionOut:
    ps = get_or_404(db, session_id)
    if body.name is not None:
        ps.name = body.name.strip()
    if "notes" in body.model_fields_set:
        ps.notes = body.notes
    try:
        changed = sessions.set_photos(db, ps, body.add, body.remove)
    except sessions.SessionError as exc:
        raise bad(exc) from exc
    measure_after(background, request, changed)
    return session_out(ps)


@router.delete("/sessions/{session_id}", status_code=http.HTTP_204_NO_CONTENT)
def delete_session(session_id: int, db: SessionDep, store: StoreDep) -> None:
    ps = get_or_404(db, session_id)
    try:
        sessions.delete(db, store, ps)
    except sessions.SessionError as exc:
        raise HTTPException(http.HTTP_409_CONFLICT, str(exc)) from exc


def _after_card(
    card: SessionCard, ps: PhotoSession, background: BackgroundTasks, request: Request
) -> SessionOut:
    if card.status == "ok":
        measure_after(background, request, sorted({p.item_id for p in ps.photos}))
    return session_out(ps)


@router.post("/sessions/{session_id}/card", response_model=SessionOut)
def card_from_photo(
    session_id: int,
    body: CardFromPhoto,
    db: SessionDep,
    store: StoreDep,
    background: BackgroundTasks,
    request: Request,
) -> SessionOut:
    """Mark the grey card in one of the session's photographs. A refused card is stored
    with the reason and changes nothing else."""
    ps = get_or_404(db, session_id)
    photo = get_photo_or_404(db, body.photo_id)
    if photo.session_id != ps.id:
        raise HTTPException(
            http.HTTP_422_UNPROCESSABLE_CONTENT,
            f"photograph {photo.id} (No. {photo.item_id:03d}) is not in this session; add it first",
        )
    r = body.rect
    try:
        card = sessions.set_card(
            db, store, ps, correction.Rect(r.x, r.y, r.w, r.h), photo_id=photo.id
        )
    except sessions.SessionError as exc:
        raise bad(exc) from exc
    return _after_card(card, ps, background, request)


@router.post("/sessions/{session_id}/card/upload", response_model=SessionOut)
async def card_from_upload(
    session_id: int,
    file: Annotated[UploadFile, File(description="A photograph of the grey card")],
    x: Annotated[int, Form(ge=0)],
    y: Annotated[int, Form(ge=0)],
    w: Annotated[int, Form(gt=0)],
    h: Annotated[int, Form(gt=0)],
    db: SessionDep,
    store: StoreDep,
    settings: SettingsDep,
    background: BackgroundTasks,
    request: Request,
) -> SessionOut:
    """A separate photograph of the card, taken in the session's light. The rectangle is
    on its working image (normalised like any upload)."""
    ps = get_or_404(db, session_id)
    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(http.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "file too large")
    try:
        card = sessions.set_card(
            db,
            store,
            ps,
            correction.Rect(x, y, w, h),
            upload=data,
            long_side=settings.working_long_side,
        )
    except sessions.SessionError as exc:
        raise bad(exc) from exc
    return _after_card(card, ps, background, request)


@router.get("/sessions/{session_id}/cards/{version}/file", response_class=FileResponse)
def card_file(session_id: int, version: int, db: SessionDep, store: StoreDep) -> FileResponse:
    ps = get_or_404(db, session_id)
    if not any(c.version == version for c in ps.cards):
        raise HTTPException(http.HTTP_404_NOT_FOUND, f"no card version {version}")
    return FileResponse(store.card_path(session_id, version), media_type="image/png")


@router.get("/items/{item_id}/corrected", response_class=FileResponse)
def corrected_file(
    item_id: int, db: SessionDep, store: StoreDep, photo: PhotoParam = None
) -> FileResponse:
    """A photograph's working image corrected with its session's current card."""
    p = item_photo_or_404(get_item_or_404(db, item_id), photo)
    corr = sessions.ensure_correction(db, store, p)
    if corr is None:
        raise HTTPException(http.HTTP_404_NOT_FOUND, "no accepted grey card for this photograph")
    return FileResponse(store.corrected_path(p, corr.card_id), media_type="image/png")
