"""colour roles: the owner's base / accent corrections of measured colours

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-23 05:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "colour_roles",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("hex", sa.String(length=7), nullable=False),
        sa.Column("role", sa.String(length=6), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("role IN ('base', 'accent')", name="colour_role_role"),
        sa.ForeignKeyConstraint(["item_id"], ["items.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("item_id", "hex", name="uq_colour_role_item_hex"),
    )
    with op.batch_alter_table("colour_roles", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_colour_roles_item_id"), ["item_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("colour_roles", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_colour_roles_item_id"))
    op.drop_table("colour_roles")
