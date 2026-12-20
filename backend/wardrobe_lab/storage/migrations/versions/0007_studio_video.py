"""studio video: media, exports, transitions, voiceover, board versions

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-20 23:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "studio_media",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("original_ext", sa.String(length=16), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("has_audio", sa.Boolean(), nullable=False),
        sa.Column("had_location", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("kind IN ('video', 'photo', 'audio')", name="studio_media_kind"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sha256"),
    )
    op.create_table(
        "studio_exports",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("storyboard_id", sa.Integer(), nullable=False),
        sa.Column("storyboard_version", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("scope", sa.String(length=8), nullable=False),
        sa.Column("scene_id", sa.Integer(), nullable=True),
        sa.Column("format", sa.String(length=8), nullable=False),
        sa.Column("settings", sa.JSON(), nullable=False),
        sa.Column("manifest", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("progress", sa.Float(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("files", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("scope IN ('board', 'scene')", name="studio_export_scope"),
        sa.CheckConstraint(
            "status IN ('receiving', 'encoding', 'done', 'failed')", name="studio_export_status"
        ),
        sa.ForeignKeyConstraint(["storyboard_id"], ["storyboards.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_studio_exports_storyboard_id"), "studio_exports", ["storyboard_id"], unique=False
    )
    with op.batch_alter_table("storyboards") as batch:
        batch.add_column(sa.Column("version", sa.Integer(), nullable=False, server_default="1"))
        batch.add_column(sa.Column("voiceover_id", sa.Integer(), nullable=True))
        batch.add_column(
            sa.Column("voiceover_offset_ms", sa.Integer(), nullable=False, server_default="0")
        )
        batch.add_column(
            sa.Column("voiceover_volume", sa.Float(), nullable=False, server_default="1.0")
        )
        batch.create_foreign_key(
            "fk_storyboards_voiceover_id",
            "studio_media",
            ["voiceover_id"],
            ["id"],
            ondelete="SET NULL",
        )
    with op.batch_alter_table("scenes") as batch:
        batch.add_column(
            sa.Column("transition", sa.String(length=16), nullable=False, server_default="cut")
        )
        batch.add_column(sa.Column("media_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("trim_in_ms", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("trim_out_ms", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("mute", sa.Boolean(), nullable=False, server_default="0"))
        batch.create_foreign_key(
            "fk_scenes_media_id", "studio_media", ["media_id"], ["id"], ondelete="SET NULL"
        )


def downgrade() -> None:
    with op.batch_alter_table("scenes") as batch:
        batch.drop_constraint("fk_scenes_media_id", type_="foreignkey")
        for c in ("mute", "trim_out_ms", "trim_in_ms", "media_id", "transition"):
            batch.drop_column(c)
    with op.batch_alter_table("storyboards") as batch:
        batch.drop_constraint("fk_storyboards_voiceover_id", type_="foreignkey")
        for c in ("voiceover_volume", "voiceover_offset_ms", "voiceover_id", "version"):
            batch.drop_column(c)
    op.drop_index(op.f("ix_studio_exports_storyboard_id"), table_name="studio_exports")
    op.drop_table("studio_exports")
    op.drop_table("studio_media")
