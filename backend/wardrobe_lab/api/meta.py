"""Health and metadata routes."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from wardrobe_lab import __version__
from wardrobe_lab.statements import DESCRIPTIONS, StatementKind

router = APIRouter(tags=["meta"])


class Health(BaseModel):
    status: Literal["ok"]
    version: str


class StatementKindInfo(BaseModel):
    kind: StatementKind
    description: str


@router.get("/health", response_model=Health)
def health() -> Health:
    return Health(status="ok", version=__version__)


@router.get("/statement-kinds", response_model=list[StatementKindInfo])
def statement_kinds() -> list[StatementKindInfo]:
    return [StatementKindInfo(kind=k, description=DESCRIPTIONS[k]) for k in StatementKind]
