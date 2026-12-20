"""Studio video renders: plan, receive frames, encode with the local ffmpeg, download."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request, status
from fastapi.responses import FileResponse

from wardrobe_lab.api.deps import SessionDep, SettingsDep
from wardrobe_lab.api.schemas import FramesIn, RenderCreate, RenderOut
from wardrobe_lab.services import render as svc
from wardrobe_lab.storage.models import Storyboard, StudioExport

router = APIRouter(prefix="/studio", tags=["studio"])

MAX_FRAME_BYTES = 40_000_000
MEDIA_TYPES = {".mp4": "video/mp4", ".zip": "application/zip", ".json": "application/json"}


def render_out(e: StudioExport) -> RenderOut:
    s = e.settings
    return RenderOut.model_validate(
        {
            "id": e.id,
            "storyboard_id": e.storyboard_id,
            "storyboard_version": e.storyboard_version,
            "scope": e.scope,
            "format": e.format,
            "status": e.status,
            "progress": e.progress,
            "error": e.error,
            "fps": s["fps"],
            "width": s["width"],
            "height": s["height"],
            "total_frames": s["total_frames"],
            "overlay_frames": s["overlay_frames"],
            "scenes": s["scenes"],
            "files": e.files,
            "created_at": e.created_at,
            "finished_at": e.finished_at,
        }
    )


def get_export(session: SessionDep, export_id: int) -> StudioExport:
    e = session.get(StudioExport, export_id)
    if e is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no render with id {export_id}")
    return e


@router.post("/renders", response_model=RenderOut, status_code=status.HTTP_201_CREATED)
def create_render(session: SessionDep, settings: SettingsDep, body: RenderCreate) -> RenderOut:
    """Checks the board can be rendered (no placeholders, no scene without its data) and
    returns the frames the browser should send."""
    board = session.get(Storyboard, body.storyboard_id)
    if board is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no storyboard {body.storyboard_id}")
    if board.version != body.storyboard_version:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"the board changed (version {board.version}, rendered from "
            f"{body.storyboard_version}); reload it and export again",
        )
    try:
        export = svc.plan(
            session,
            settings,
            board,
            scope=body.scope,
            scene_id=body.scene_id,
            labels=body.labels,
            overlay_frames=body.overlay_frames,
            per_scene=body.per_scene,
            manifest=body.manifest,
            sources_text=body.sources_text,
            captions=body.captions,
        )
    except svc.RenderBlocked as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            {"message": "these scenes cannot be exported yet", "reasons": exc.reasons},
        ) from exc
    except svc.RenderError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    return render_out(export)


@router.get("/renders/{export_id}", response_model=RenderOut)
def read_render(session: SessionDep, export_id: int) -> RenderOut:
    return render_out(get_export(session, export_id))


@router.put(
    "/renders/{export_id}/frames",
    response_model=FramesIn,
    openapi_extra={"requestBody": {"content": {"image/png": {"schema": {"type": "string"}}}}},
)
async def put_frames(
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    export_id: int,
    scene_id: int,
    start: Annotated[int, Query(ge=0)],
    count: Annotated[int, Query(ge=1)] = 1,
    layer: Annotated[str, Query(pattern="^(video|overlay)$")] = "video",
) -> FramesIn:
    """One distinct frame (PNG at the format's size), shown for `count` frames from `start`."""
    export = get_export(session, export_id)
    body = await request.body()
    if len(body) > MAX_FRAME_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "frame too large")
    try:
        n = svc.receive_frames(
            settings, export, scene_id=scene_id, layer=layer, start=start, count=count, png=body
        )
    except svc.RenderError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    return FramesIn(received=n)


@router.post("/renders/{export_id}/encode", response_model=RenderOut)
def encode_render(
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    export_id: int,
    tasks: BackgroundTasks,
) -> RenderOut:
    export = get_export(session, export_id)
    if export.status != "receiving":
        raise HTTPException(status.HTTP_409_CONFLICT, f"this render is {export.status}")
    gaps = svc.missing_frames(settings, export)
    if gaps:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "; ".join(gaps))
    export.status = "encoding"
    session.commit()
    tasks.add_task(svc.encode_in_background, request.app.state.session_factory, settings, export.id)
    return render_out(export)


@router.get("/renders/{export_id}/files/{name:path}", response_class=FileResponse)
def render_file(
    session: SessionDep, settings: SettingsDep, export_id: int, name: str
) -> FileResponse:
    export = get_export(session, export_id)
    path = svc.served(settings, export, name)
    if path is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"this render has no {name}")
    board = name.rsplit("/", 1)[-1]
    return FileResponse(
        path,
        media_type=MEDIA_TYPES.get(path.suffix, "text/plain"),
        filename=f"wardrobe-lab_render{export.id}_{board}",
        headers={"Cache-Control": "private, no-cache"},
    )
