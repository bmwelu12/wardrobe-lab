"""Helpers for Alembic migrations on SQLite."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import sqlalchemy as sa
from alembic import op


@contextmanager
def keep_autoincrement(table: str) -> Iterator[None]:
    """Keep a table's AUTOINCREMENT counter through a batch rebuild.

    SQLite remembers the largest id ever used in `sqlite_sequence`. Rebuilding the table
    (Alembic's batch mode copies it into a new one) starts that counter again from the
    largest id still present, so the number of a deleted last row would be handed out
    again. Catalogue numbers are never reused, so the old counter is put back.
    """
    bind = op.get_bind()
    q = sa.text("SELECT seq FROM sqlite_sequence WHERE name = :t")
    before = bind.execute(q, {"t": table}).scalar()
    yield
    if before is None:
        return
    after = bind.execute(q, {"t": table}).scalar()
    if after is None:
        bind.execute(
            sa.text("INSERT INTO sqlite_sequence (name, seq) VALUES (:t, :s)"),
            {"t": table, "s": before},
        )
    elif after < before:
        bind.execute(
            sa.text("UPDATE sqlite_sequence SET seq = :s WHERE name = :t"),
            {"t": table, "s": before},
        )
