"""FastAPI application factory and local runner."""

from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from wardrobe_lab import __version__
from wardrobe_lab.api import (
    analysis,
    experiments,
    guide,
    items,
    masks,
    meta,
    renders,
    sessions,
    similarity,
    studio,
    studio_media,
    styling,
)
from wardrobe_lab.config import Settings, get_settings
from wardrobe_lab.storage.db import database_url, make_engine, migrate, session_factory
from wardrobe_lab.storage.files import FileStore


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    url = database_url(settings.data_dir)
    saved = migrate(url)
    if saved is not None:
        logging.getLogger("wardrobe_lab").warning(
            "database backed up to %s before migrating", saved
        )
    engine = make_engine(url)
    app = FastAPI(
        title="The Wardrobe Lab",
        version=__version__,
        description="Local API for computational experiments on a personal wardrobe.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(meta.router, prefix="/api")
    app.include_router(items.router, prefix="/api")
    app.include_router(masks.router, prefix="/api")
    app.include_router(analysis.router, prefix="/api")
    app.include_router(similarity.router, prefix="/api")
    app.include_router(studio.router, prefix="/api")
    app.include_router(studio_media.router, prefix="/api")
    app.include_router(renders.router, prefix="/api")
    app.include_router(experiments.router, prefix="/api")
    app.include_router(styling.router, prefix="/api")
    app.include_router(sessions.router, prefix="/api")
    app.include_router(guide.router, prefix="/api")
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory(engine)
    app.state.store = FileStore(settings.data_dir)
    return app


def run() -> None:
    """Start the API on the configured loopback address."""
    import uvicorn

    settings = get_settings()
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port)


if __name__ == "__main__":
    run()
