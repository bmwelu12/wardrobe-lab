from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from wardrobe_lab.storage.db import database_url, make_engine, migrate
from wardrobe_lab.storage.models import Base


def test_migrations_match_models(tmp_path: Path) -> None:
    url = database_url(tmp_path)
    migrate(url)
    with make_engine(url).connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []


def test_migrate_is_idempotent(tmp_path: Path) -> None:
    url = database_url(tmp_path)
    migrate(url)
    migrate(url)
