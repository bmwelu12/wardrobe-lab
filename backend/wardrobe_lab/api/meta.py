"""Health and metadata routes."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel

from wardrobe_lab import __version__
from wardrobe_lab.statements import DESCRIPTIONS, StatementKind

router = APIRouter(tags=["meta"])


class Health(BaseModel):
    status: Literal["ok"]
    version: str
    read_only: bool = False


class StatementKindInfo(BaseModel):
    kind: StatementKind
    description: str


@router.get("/health", response_model=Health)
def health(request: Request) -> Health:
    return Health(
        status="ok",
        version=__version__,
        read_only=bool(request.app.state.settings.read_only),
    )


@router.get("/statement-kinds", response_model=list[StatementKindInfo])
def statement_kinds() -> list[StatementKindInfo]:
    return [StatementKindInfo(kind=k, description=DESCRIPTIONS[k]) for k in StatementKind]
