"""FastAPI dependencies: settings, database session, file store."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from wardrobe_lab.config import Settings
from wardrobe_lab.storage.files import FileStore


def get_settings_dep(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_store(request: Request) -> FileStore:
    store: FileStore = request.app.state.store
    return store


def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as session:
        yield session


SettingsDep = Annotated[Settings, Depends(get_settings_dep)]
StoreDep = Annotated[FileStore, Depends(get_store)]
SessionDep = Annotated[Session, Depends(get_session)]
