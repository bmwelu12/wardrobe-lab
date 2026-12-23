"""FastAPI application factory and local runner."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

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

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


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
    docs = not settings.read_only
    app = FastAPI(
        title="The Wardrobe Lab",
        version=__version__,
        description="Local API for computational experiments on a personal wardrobe.",
        docs_url="/docs" if docs else None,
        redoc_url="/redoc" if docs else None,
        openapi_url="/openapi.json" if docs else None,
    )
    if settings.read_only:

        @app.middleware("http")
        async def refuse_changes(
            request: Request, call_next: Callable[[Request], Awaitable[Response]]
        ) -> Response:
            # A preview shows the collection; nobody can upload, edit, delete or render.
            if request.method not in SAFE_METHODS:
                return JSONResponse(
                    {"detail": "This is a read-only preview: changes are switched off."},
                    status_code=403,
                )
            return await call_next(request)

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
