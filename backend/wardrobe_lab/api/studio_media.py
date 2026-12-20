"""Your Studio media: upload, list, serve the stripped copies, delete.

Originals are stored but never served. Only stripped copies (proxy video, photo, audio,
poster) leave the file store, and only to this machine's browser."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select

from wardrobe_lab.api.deps import SessionDep, SettingsDep
from wardrobe_lab.api.schemas import MediaOut
from wardrobe_lab.services import media as svc
from wardrobe_lab.services import studio
from wardrobe_lab.storage.models import StudioMedia

router = APIRouter(prefix="/studio", tags=["studio"])

CHUNK = 1 << 20


def media_out(session: SessionDep, m: StudioMedia) -> MediaOut:
    scenes, boards = svc.users(session, m)
    return MediaOut.model_validate(
        {
            "id": m.id,
            "kind": m.kind,
            "original_filename": m.original_filename,
            "duration_ms": m.duration_ms,
            "width": m.width,
            "height": m.height,
            "has_audio": m.has_audio,
            "had_location": m.had_location,
            "created_at": m.created_at,
            "urls": studio.media_urls(m),
            "used_by": len(scenes) + len(boards),
        }
    )


def get_media(session: SessionDep, media_id: int) -> StudioMedia:
    m = session.get(StudioMedia, media_id)
    if m is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no media with id {media_id}")
    return m


@router.get("/media", response_model=list[MediaOut])
def list_media(session: SessionDep) -> list[MediaOut]:
    rows = session.scalars(select(StudioMedia).order_by(StudioMedia.id.desc())).all()
    return [media_out(session, m) for m in rows]


@router.post("/media", response_model=MediaOut, status_code=status.HTTP_201_CREATED)
async def upload_media(session: SessionDep, settings: SettingsDep, file: UploadFile) -> MediaOut:
    """A clip, photo or audio file. Location and every other metadata are stripped from the
    copies the Studio uses; the original stays in data/studio/media/ and is never served."""
    chunks: list[bytes] = []
    size = 0
    while chunk := await file.read(CHUNK):
        size += len(chunk)
        if size > settings.max_media_bytes:
            raise HTTPException(
                status.HTTP_413_CONTENT_TOO_LARGE,
                f"{file.filename} is over {settings.max_media_bytes // 1_000_000} MB",
            )
        chunks.append(chunk)
    try:
        m = svc.ingest(session, settings, b"".join(chunks), file.filename)
    except svc.MediaError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    return media_out(session, m)


@router.get("/media/{media_id}", response_model=MediaOut)
def read_media(session: SessionDep, media_id: int) -> MediaOut:
    return media_out(session, get_media(session, media_id))


@router.get(
    "/media/{media_id}/{kind}",
    response_class=FileResponse,
    responses={404: {"description": "No such copy"}},
)
def serve_media(
    session: SessionDep,
    settings: SettingsDep,
    media_id: int,
    kind: Literal["proxy", "audio", "photo", "poster"],
) -> FileResponse:
    m = get_media(session, media_id)
    path = svc.served_path(settings, m, kind)
    if path is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"this {m.kind} has no {kind}")
    return FileResponse(
        path, media_type=svc.SERVED[kind][1], headers={"Cache-Control": "private, no-cache"}
    )


@router.delete("/media/{media_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_media(session: SessionDep, settings: SettingsDep, media_id: int) -> Response:
    svc.delete(session, settings, get_media(session, media_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
