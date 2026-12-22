"""Content Studio routes: templates, storyboards, scenes (with resolved data)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import select

from wardrobe_lab.api.deps import SessionDep
from wardrobe_lab.api.schemas import (
    SceneCreate,
    SceneOrder,
    SceneOut,
    ScenePhoto,
    SceneUpdate,
    StoryboardCreate,
    StoryboardOut,
    StoryboardUpdate,
    TemplateOut,
)
from wardrobe_lab.services import studio
from wardrobe_lab.storage.models import Scene, Storyboard, StudioMedia

router = APIRouter(prefix="/studio", tags=["studio"])


def scene_out(session: SessionDep, scene: Scene) -> SceneOut:
    r = studio.resolve(session, scene)
    return SceneOut.model_validate(
        {
            "id": scene.id,
            "position": scene.position,
            "template": scene.template,
            "text": scene.text,
            "bindings": scene.bindings,
            "duration_ms": scene.duration_ms,
            "entrance": scene.entrance,
            "transition": scene.transition,
            "media_id": scene.media_id,
            "trim_in_ms": scene.trim_in_ms,
            "trim_out_ms": scene.trim_out_ms,
            "mute": scene.mute,
            "status": r.status,
            "issues": r.issues,
            "data": r.data,
            "tokens": r.tokens,
            "sources": r.sources,
        }
    )


def media_data(m: StudioMedia) -> dict[str, Any]:
    return {
        "id": m.id,
        "kind": m.kind,
        "width": m.width,
        "height": m.height,
        "duration_ms": m.duration_ms,
        "has_audio": m.has_audio,
        "urls": studio.media_urls(m),
    }


def board_out(session: SessionDep, board: Storyboard) -> StoryboardOut:
    vo = board.voiceover
    return StoryboardOut.model_validate(
        {
            "id": board.id,
            "experiment_id": board.experiment_id,
            "title": board.title,
            "format": board.format,
            "ground": board.ground,
            "safe_zones": board.safe_zones,
            "version": board.version,
            "voiceover": {
                "media": media_data(vo),
                "offset_ms": board.voiceover_offset_ms,
                "volume": board.voiceover_volume,
            }
            if vo is not None
            else None,
            "timeline": studio.timeline(board),
            "created_at": board.created_at,
            "updated_at": board.updated_at,
            "scenes": [scene_out(session, s) for s in board.scenes],
        }
    )


def get_board(session: SessionDep, board_id: int) -> Storyboard:
    board = session.get(Storyboard, board_id)
    if board is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no storyboard with id {board_id}")
    return board


def get_scene(session: SessionDep, scene_id: int) -> Scene:
    scene = session.get(Scene, scene_id)
    if scene is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no scene with id {scene_id}")
    return scene


@router.get("/templates", response_model=list[TemplateOut])
def list_templates() -> list[TemplateOut]:
    return [
        TemplateOut(
            name=t.name,
            label=t.label,
            needs_item=t.needs_item,
            needs_colour=t.needs_colour,
            needs_print=t.needs_print,
            min_items=t.items[0],
            max_items=t.items[1],
            needs_finding=t.needs_finding,
            needs_outfit=t.needs_outfit,
            needs_media=t.needs_media,
            animated=t.animated,
            default_text=t.default_text,
        )
        for t in studio.TEMPLATES.values()
    ]


@router.get("/storyboards", response_model=list[StoryboardOut])
def list_boards(session: SessionDep) -> list[StoryboardOut]:
    boards = session.scalars(select(Storyboard).order_by(Storyboard.id)).all()
    return [board_out(session, b) for b in boards]


@router.post("/storyboards", response_model=StoryboardOut, status_code=status.HTTP_201_CREATED)
def create_board(session: SessionDep, body: StoryboardCreate) -> StoryboardOut:
    board = Storyboard(experiment_id=body.experiment_id, title=body.title, safe_zones={})
    session.add(board)
    session.commit()
    return board_out(session, board)


@router.post(
    "/storyboards/default", response_model=StoryboardOut, status_code=status.HTTP_201_CREATED
)
def create_default_board(
    session: SessionDep, experiment: str = Query("e001", max_length=32)
) -> StoryboardOut:
    """The Experiment 001 storyboard (R8.19), built from what is measured now."""
    try:
        board = studio.default_board(session, experiment)
    except studio.StudioError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    return board_out(session, board)


@router.post(
    "/storyboards/{board_id}/duplicate",
    response_model=StoryboardOut,
    status_code=status.HTTP_201_CREATED,
)
def duplicate_board(session: SessionDep, board_id: int) -> StoryboardOut:
    return board_out(session, studio.duplicate(session, get_board(session, board_id)))


def get_media(session: SessionDep, media_id: int) -> StudioMedia:
    media = session.get(StudioMedia, media_id)
    if media is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"no media with id {media_id}")
    return media


@router.get("/storyboards/{board_id}", response_model=StoryboardOut)
def read_board(session: SessionDep, board_id: int) -> StoryboardOut:
    return board_out(session, get_board(session, board_id))


@router.patch("/storyboards/{board_id}", response_model=StoryboardOut)
def update_board(session: SessionDep, board_id: int, body: StoryboardUpdate) -> StoryboardOut:
    board = get_board(session, board_id)
    if "voiceover_id" in body.model_fields_set:
        if body.voiceover_id is not None and get_media(session, body.voiceover_id).kind not in (
            "audio",
            "video",
        ):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "a voiceover is an audio file or a clip"
            )
        if body.voiceover_id is not None and not get_media(session, body.voiceover_id).has_audio:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "that file has no sound")
        board.voiceover_id = body.voiceover_id
    changes = body.model_dump(exclude_unset=True, exclude_none=True, exclude={"voiceover_id"})
    if "safe_zones" in changes:
        board.safe_zones = {**board.safe_zones, **changes.pop("safe_zones")}
    for key, value in changes.items():
        setattr(board, key, value)
    board.version += 1
    session.commit()
    session.refresh(board)
    return board_out(session, board)


@router.delete("/storyboards/{board_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_board(session: SessionDep, board_id: int) -> Response:
    session.delete(get_board(session, board_id))
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/storyboards/{board_id}/scenes",
    response_model=StoryboardOut,
    status_code=status.HTTP_201_CREATED,
)
def add_scene(session: SessionDep, board_id: int, body: SceneCreate) -> StoryboardOut:
    board = get_board(session, board_id)
    try:
        studio.add_scene(
            session,
            board,
            body.template,
            body.item_id,
            body.item_ids,
            body.finding,
            body.recommendation,
            get_media(session, body.media_id) if body.media_id is not None else None,
            body.photo_id,
        )
    except studio.StudioError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    return board_out(session, board)


@router.put("/storyboards/{board_id}/order", response_model=StoryboardOut)
def reorder(session: SessionDep, board_id: int, body: SceneOrder) -> StoryboardOut:
    board = get_board(session, board_id)
    if sorted(body.scene_ids) != sorted(s.id for s in board.scenes):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "the order must list every scene once"
        )
    by_id = {s.id: s for s in board.scenes}
    for pos, sid in enumerate(body.scene_ids):
        by_id[sid].position = pos
    board.version += 1
    session.commit()
    session.refresh(board)
    return board_out(session, board)


@router.patch("/scenes/{scene_id}", response_model=SceneOut)
def update_scene(session: SessionDep, scene_id: int, body: SceneUpdate) -> SceneOut:
    scene = get_scene(session, scene_id)
    if body.text is not None:
        fields = set(studio.TEMPLATES[scene.template].default_text)
        unknown = set(body.text) - fields
        if unknown:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"{scene.template} has no text field {sorted(unknown)[0]!r}",
            )
        scene.text = {**scene.text, **body.text}
    if body.entrance is not None:
        scene.entrance = body.entrance
    if body.duration_ms is not None:
        scene.duration_ms = body.duration_ms
    if body.transition is not None:
        scene.transition = body.transition
    if body.mute is not None:
        scene.mute = body.mute
    if "media_id" in body.model_fields_set:
        if body.media_id is None:
            scene.media_id = None
        else:
            media = get_media(session, body.media_id)
            if media.kind == "audio":
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT,
                    "a scene shows a clip or a photo; audio goes on the voiceover",
                )
            if media.id != scene.media_id:
                scene.trim_in_ms, scene.trim_out_ms = 0, None
            scene.media_id = media.id
        session.flush()
        session.refresh(scene)
    trim_in = body.trim_in_ms if body.trim_in_ms is not None else scene.trim_in_ms
    trim_out = body.trim_out_ms if "trim_out_ms" in body.model_fields_set else scene.trim_out_ms
    if "trim_in_ms" in body.model_fields_set or "trim_out_ms" in body.model_fields_set:
        m = scene.media
        if m is None or m.kind != "video" or not m.duration_ms:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "only a clip can be trimmed")
        end = trim_out if trim_out is not None else m.duration_ms
        if not 0 <= trim_in < end <= m.duration_ms or end - trim_in < 100:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"trim within the clip's {m.duration_ms / 1000:.1f} s, in before out, "
                "at least 0.1 s apart",
            )
        scene.trim_in_ms, scene.trim_out_ms = trim_in, trim_out
    scene.storyboard.version += 1
    session.commit()
    return scene_out(session, scene)


@router.post("/scenes/{scene_id}/update-bindings", response_model=SceneOut)
def refresh_bindings(session: SessionDep, scene_id: int) -> SceneOut:
    scene = get_scene(session, scene_id)
    try:
        studio.update_bindings(session, scene)
    except studio.StudioError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    return scene_out(session, scene)


@router.put("/scenes/{scene_id}/photo", response_model=SceneOut)
def choose_photo(session: SessionDep, scene_id: int, body: ScenePhoto) -> SceneOut:
    """Show another photograph of the scene's specimen (its current results are pinned)."""
    scene = get_scene(session, scene_id)
    try:
        studio.set_photo(session, scene, body.photo_id)
    except studio.StudioError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    return scene_out(session, scene)


@router.delete("/scenes/{scene_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_scene(session: SessionDep, scene_id: int) -> Response:
    scene = get_scene(session, scene_id)
    board = scene.storyboard
    board.scenes.remove(scene)
    session.delete(scene)
    for pos, s in enumerate(sorted(board.scenes, key=lambda s: s.position)):
        s.position = pos
    board.version += 1
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
