"""photo sessions, grey cards, corrected images, capture dates

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-21 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from wardrobe_lab.storage.migration_helpers import keep_autoincrement

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "photo_sessions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "session_cards",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(length=8), nullable=False),
        sa.Column("source_item_id", sa.Integer(), nullable=True),
        sa.Column("rect", sa.JSON(), nullable=False),
        sa.Column("method", sa.String(length=64), nullable=False),
        sa.Column("method_version", sa.String(length=16), nullable=False),
        sa.Column("params", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=8), nullable=False),
        sa.Column("refusal_reason", sa.String(length=400), nullable=True),
        sa.Column("values", sa.JSON(), nullable=True),
        sa.Column("working_sha256", sa.String(length=64), nullable=False),
        sa.Column("is_current", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('ok', 'refused')", name="session_card_status"),
        sa.CheckConstraint("source IN ('item', 'upload')", name="session_card_source"),
        sa.ForeignKeyConstraint(["session_id"], ["photo_sessions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_item_id"], ["items.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id", "version", name="uq_session_card_version"),
    )
    op.create_index(
        op.f("ix_session_cards_session_id"), "session_cards", ["session_id"], unique=False
    )
    op.create_table(
        "item_corrections",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("card_id", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("clipped_share", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["item_id"], ["items.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["card_id"], ["session_cards.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("item_id", "card_id", name="uq_item_correction"),
    )
    op.create_index(
        op.f("ix_item_corrections_item_id"), "item_corrections", ["item_id"], unique=False
    )
    op.create_index(
        op.f("ix_item_corrections_card_id"), "item_corrections", ["card_id"], unique=False
    )
    with (
        keep_autoincrement("items"),
        op.batch_alter_table("items", table_kwargs={"sqlite_autoincrement": True}) as batch,
    ):
        batch.add_column(sa.Column("captured_on", sa.Date(), nullable=True))
        batch.add_column(
            sa.Column(
                "captured_on_checked", sa.Boolean(), nullable=False, server_default=sa.false()
            )
        )
        batch.add_column(sa.Column("session_id", sa.Integer(), nullable=True))
        batch.create_index(batch.f("ix_items_session_id"), ["session_id"], unique=False)
        batch.create_foreign_key(
            "fk_items_session_id", "photo_sessions", ["session_id"], ["id"], ondelete="SET NULL"
        )
    with op.batch_alter_table("analysis_results") as batch:
        batch.add_column(sa.Column("correction_id", sa.Integer(), nullable=True))
        batch.create_index(
            batch.f("ix_analysis_results_correction_id"), ["correction_id"], unique=False
        )
        batch.create_foreign_key(
            "fk_analysis_results_correction_id",
            "item_corrections",
            ["correction_id"],
            ["id"],
            ondelete="CASCADE",
        )


def downgrade() -> None:
    with op.batch_alter_table("analysis_results") as batch:
        batch.drop_constraint("fk_analysis_results_correction_id", type_="foreignkey")
        batch.drop_index(batch.f("ix_analysis_results_correction_id"))
        batch.drop_column("correction_id")
    with (
        keep_autoincrement("items"),
        op.batch_alter_table("items", table_kwargs={"sqlite_autoincrement": True}) as batch,
    ):
        batch.drop_constraint("fk_items_session_id", type_="foreignkey")
        batch.drop_index(batch.f("ix_items_session_id"))
        for c in ("session_id", "captured_on_checked", "captured_on"):
            batch.drop_column(c)
    op.drop_index(op.f("ix_item_corrections_card_id"), table_name="item_corrections")
    op.drop_index(op.f("ix_item_corrections_item_id"), table_name="item_corrections")
    op.drop_table("item_corrections")
    op.drop_index(op.f("ix_session_cards_session_id"), table_name="session_cards")
    op.drop_table("session_cards")
    op.drop_table("photo_sessions")
