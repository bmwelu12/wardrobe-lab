"""Database engine, sessions and migrations."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

MIGRATIONS = Path(__file__).resolve().parent / "migrations"


def database_url(data_dir: Path) -> str:
    return f"sqlite:///{data_dir / 'lab.sqlite3'}"


def make_engine(url: str) -> Engine:
    engine = create_engine(url, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _record):  # type: ignore[no-untyped-def]
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys = ON")
        cur.execute("PRAGMA journal_mode = WAL")
        cur.close()

    return engine


def alembic_config(url: str) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def pending_migrations(url: str) -> bool:
    """True when the database exists, holds a schema and is behind the code."""
    from alembic.runtime.migration import MigrationContext
    from alembic.script import ScriptDirectory

    head = ScriptDirectory.from_config(alembic_config(url)).get_current_head()
    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            current = MigrationContext.configure(conn).get_current_revision()
    finally:
        engine.dispose()
    return current is not None and current != head


def backup(url: str, label: str) -> Path | None:
    """Copy the database (SQLite's online backup, consistent even in WAL mode) to
    `backups/lab-<label>-<UTC time>.sqlite3` next to it. Photographs are not copied: no
    migration touches them."""
    if not url.startswith("sqlite:///"):
        return None
    src = Path(url.removeprefix("sqlite:///"))
    if not src.exists():
        return None
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    dest = src.parent / "backups" / f"lab-{label}-{stamp}.sqlite3"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(src) as a, sqlite3.connect(dest) as b:
        a.backup(b)
    return dest


def migrate(url: str) -> Path | None:
    """Bring the database schema up to date. A database with data is backed up first;
    returns the backup's path, if one was made."""
    saved = backup(url, "before-migration") if pending_migrations(url) else None
    command.upgrade(alembic_config(url), "head")
    return saved


def session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)


def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    with factory() as session:
        yield session
