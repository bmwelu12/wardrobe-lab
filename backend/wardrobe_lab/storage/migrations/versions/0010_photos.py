"""several photos per item: photos table; masks, results and corrections per photo

Every item's photograph becomes its primary photo, kind "front", with the item's id as its
own and its files where they are (folder ""), so every stored result stays valid.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-21 22:00:00
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.types import TypeEngine

from wardrobe_lab.storage.migration_helpers import keep_autoincrement

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Columns that move from items to photos, in order.
MOVED: list[tuple[str, TypeEngine[Any]]] = [
    ("sha256", sa.String(length=64)),
    ("original_filename", sa.String(length=255)),
    ("source_format", sa.String(length=16)),
    ("byte_size", sa.Integer()),
    ("source_width", sa.Integer()),
    ("source_height", sa.Integer()),
    ("working_width", sa.Integer()),
    ("working_height", sa.Integer()),
    ("scale_factor", sa.Float()),
    ("exif_orientation", sa.Integer()),
    ("had_icc_profile", sa.Boolean()),
    ("had_alpha", sa.Boolean()),
    ("low_resolution", sa.Boolean()),
    ("normalise_version", sa.String(length=16)),
]
NULLABLE = [("captured_on", sa.Date()), ("captured_on_checked", sa.Boolean())]
NAMES = [n for n, _ in MOVED] + ["captured_on", "captured_on_checked", "session_id"]


def upgrade() -> None:
    op.create_table(
        "photos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("is_primary", sa.Boolean(), nullable=False),
        sa.Column("folder", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        *[sa.Column(n, t, nullable=False) for n, t in MOVED],
        sa.Column("captured_on", sa.Date(), nullable=True),
        sa.Column("captured_on_checked", sa.Boolean(), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("kind IN ('front', 'back', 'detail')", name="photo_kind"),
        sa.ForeignKeyConstraint(["item_id"], ["items.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["session_id"], ["photo_sessions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sqlite_autoincrement=True,
    )
    op.create_index(op.f("ix_photos_item_id"), "photos", ["item_id"], unique=False)
    op.create_index(op.f("ix_photos_sha256"), "photos", ["sha256"], unique=True)
    op.create_index(op.f("ix_photos_session_id"), "photos", ["session_id"], unique=False)
    cols = ", ".join(NAMES)
    op.execute(
        f"INSERT INTO photos (id, item_id, kind, is_primary, folder, created_at, {cols}) "
        f"SELECT id, id, 'front', 1, '', created_at, {cols} FROM items"
    )

    for table in ("masks", "analysis_results", "item_corrections"):
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("photo_id", sa.Integer(), nullable=True))
        op.execute(f"UPDATE {table} SET photo_id = item_id")
        with op.batch_alter_table(table) as batch:
            batch.alter_column("photo_id", existing_type=sa.Integer(), nullable=False)
            batch.create_index(batch.f(f"ix_{table}_photo_id"), ["photo_id"], unique=False)
            batch.create_foreign_key(
                f"fk_{table}_photo_id", "photos", ["photo_id"], ["id"], ondelete="CASCADE"
            )
            if table == "masks":
                batch.drop_constraint("uq_mask_item_version", type_="unique")
                batch.create_unique_constraint("uq_mask_photo_version", ["photo_id", "version"])
            if table == "item_corrections":
                batch.drop_constraint("uq_item_correction", type_="unique")
                batch.create_unique_constraint("uq_photo_correction", ["photo_id", "card_id"])

    with op.batch_alter_table("session_cards") as batch:
        batch.add_column(sa.Column("source_photo_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_session_cards_source_photo_id",
            "photos",
            ["source_photo_id"],
            ["id"],
            ondelete="SET NULL",
        )
    op.execute("UPDATE session_cards SET source_photo_id = source_item_id")

    with (
        keep_autoincrement("items"),
        op.batch_alter_table("items", table_kwargs={"sqlite_autoincrement": True}) as batch,
    ):
        batch.drop_constraint("fk_items_session_id", type_="foreignkey")
        batch.drop_index(batch.f("ix_items_session_id"))
        batch.drop_index(batch.f("ix_items_sha256"))
        for n in NAMES:
            batch.drop_column(n)


def downgrade() -> None:
    """Back to one photograph per item: the primary one. The others, and what was measured
    on them, are dropped (their files stay on disk)."""
    with (
        keep_autoincrement("items"),
        op.batch_alter_table("items", table_kwargs={"sqlite_autoincrement": True}) as batch,
    ):
        for n, t in MOVED:
            batch.add_column(sa.Column(n, t, nullable=True))
        batch.add_column(sa.Column("captured_on", sa.Date(), nullable=True))
        batch.add_column(
            sa.Column(
                "captured_on_checked", sa.Boolean(), nullable=False, server_default=sa.false()
            )
        )
        batch.add_column(sa.Column("session_id", sa.Integer(), nullable=True))
    assign = ", ".join(
        f"{n} = (SELECT p.{n} FROM photos p WHERE p.item_id = items.id AND p.is_primary)"
        for n in NAMES
    )
    op.execute(f"UPDATE items SET {assign}")
    for table in ("masks", "analysis_results", "item_corrections"):
        op.execute(
            f"DELETE FROM {table} WHERE photo_id NOT IN (SELECT id FROM photos WHERE is_primary)"
        )
    with (
        keep_autoincrement("items"),
        op.batch_alter_table("items", table_kwargs={"sqlite_autoincrement": True}) as batch,
    ):
        for n, t in MOVED:
            batch.alter_column(n, existing_type=t, nullable=False)
        batch.create_index(batch.f("ix_items_sha256"), ["sha256"], unique=True)
        batch.create_index(batch.f("ix_items_session_id"), ["session_id"], unique=False)
        batch.create_foreign_key(
            "fk_items_session_id", "photo_sessions", ["session_id"], ["id"], ondelete="SET NULL"
        )
    with op.batch_alter_table("session_cards") as batch:
        batch.drop_constraint("fk_session_cards_source_photo_id", type_="foreignkey")
        batch.drop_column("source_photo_id")
    for table in ("item_corrections", "analysis_results", "masks"):
        with op.batch_alter_table(table) as batch:
            if table == "masks":
                batch.drop_constraint("uq_mask_photo_version", type_="unique")
                batch.create_unique_constraint("uq_mask_item_version", ["item_id", "version"])
            if table == "item_corrections":
                batch.drop_constraint("uq_photo_correction", type_="unique")
                batch.create_unique_constraint("uq_item_correction", ["item_id", "card_id"])
            batch.drop_constraint(f"fk_{table}_photo_id", type_="foreignkey")
            batch.drop_index(batch.f(f"ix_{table}_photo_id"))
            batch.drop_column("photo_id")
    op.drop_index(op.f("ix_photos_session_id"), table_name="photos")
    op.drop_index(op.f("ix_photos_sha256"), table_name="photos")
    op.drop_index(op.f("ix_photos_item_id"), table_name="photos")
    op.drop_table("photos")
