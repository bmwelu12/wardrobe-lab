"""Content Studio routes: templates, storyboards, scenes (with resolved data)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import select

from wardrobe_lab.api.deps import SessionDep
from wardrobe_lab.api.schemas import (
    SceneCreate,
    SceneOrder,
    SceneOut,
    SceneUpdate,
    StoryboardCreate,
    StoryboardOut,
    StoryboardUpdate,
    TemplateOut,
)
from wardrobe_lab.services import studio
from wardrobe_lab.storage.models import Scene, Storyboard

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
            "status": r.status,
            "issues": r.issues,
            "data": r.data,
            "tokens": r.tokens,
            "sources": r.sources,
        }
    )


def board_out(session: SessionDep, board: Storyboard) -> StoryboardOut:
    return StoryboardOut.model_validate(
        {
            "id": board.id,
            "experiment_id": board.experiment_id,
            "title": board.title,
            "format": board.format,
            "ground": board.ground,
            "safe_zones": board.safe_zones,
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


@router.get("/storyboards/{board_id}", response_model=StoryboardOut)
def read_board(session: SessionDep, board_id: int) -> StoryboardOut:
    return board_out(session, get_board(session, board_id))


@router.patch("/storyboards/{board_id}", response_model=StoryboardOut)
def update_board(session: SessionDep, board_id: int, body: StoryboardUpdate) -> StoryboardOut:
    board = get_board(session, board_id)
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    if "safe_zones" in changes:
        board.safe_zones = {**board.safe_zones, **changes.pop("safe_zones")}
    for key, value in changes.items():
        setattr(board, key, value)
    session.commit()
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


@router.delete("/scenes/{scene_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_scene(session: SessionDep, scene_id: int) -> Response:
    scene = get_scene(session, scene_id)
    board = scene.storyboard
    board.scenes.remove(scene)
    session.delete(scene)
    for pos, s in enumerate(sorted(board.scenes, key=lambda s: s.position)):
        s.position = pos
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
