"""phase 2 + 3 schema (image hash + ocr/ai quotas)

Revision ID: 0002
Revises: 0001
Create Date: 2026-05-10
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "scam_image_hash",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("phash", sa.String(length=32), nullable=False, unique=True),
        sa.Column("label", sa.String(length=128), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("submitted_by_guild_id", sa.BigInteger(), nullable=True),
        sa.Column("approved_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_scam_image_hash_phash", "scam_image_hash", ["phash"])

    op.create_table(
        "guild_scam_image_hash",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("guild_id", sa.BigInteger(), nullable=False),
        sa.Column("phash", sa.String(length=32), nullable=False),
        sa.Column("label", sa.String(length=128), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_guild_scam_image_hash_guild_phash",
        "guild_scam_image_hash",
        ["guild_id", "phash"],
        unique=True,
    )

    op.create_table(
        "pending_hash_report",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("guild_id", sa.BigInteger(), nullable=False),
        sa.Column("reporter_user_id", sa.BigInteger(), nullable=False),
        sa.Column("phash", sa.String(length=32), nullable=False),
        sa.Column("image_url", sa.Text(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_pending_hash_report_guild_id", "pending_hash_report", ["guild_id"])
    op.create_index("ix_pending_hash_report_phash", "pending_hash_report", ["phash"])
    op.create_index("ix_pending_hash_report_created_at", "pending_hash_report", ["created_at"])

    op.create_table(
        "scam_phrase",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("guild_id", sa.BigInteger(), nullable=True),
        sa.Column("phrase", sa.String(length=256), nullable=False),
        sa.Column("is_regex", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_scam_phrase_guild_id", "scam_phrase", ["guild_id"])

    op.create_table(
        "usage_quota",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("guild_id", sa.BigInteger(), nullable=False),
        sa.Column("year_month", sa.String(length=7), nullable=False),
        sa.Column("credits_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_usage_quota_guild_month",
        "usage_quota",
        ["guild_id", "year_month"],
        unique=True,
    )

    op.create_table(
        "global_spend",
        sa.Column("year_month", sa.String(length=7), primary_key=True),
        sa.Column("cents_spent", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("ai_disabled", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("last_updated_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("global_spend")
    op.drop_index("ix_usage_quota_guild_month", table_name="usage_quota")
    op.drop_table("usage_quota")
    op.drop_index("ix_scam_phrase_guild_id", table_name="scam_phrase")
    op.drop_table("scam_phrase")
    op.drop_index("ix_pending_hash_report_created_at", table_name="pending_hash_report")
    op.drop_index("ix_pending_hash_report_phash", table_name="pending_hash_report")
    op.drop_index("ix_pending_hash_report_guild_id", table_name="pending_hash_report")
    op.drop_table("pending_hash_report")
    op.drop_index("ix_guild_scam_image_hash_guild_phash", table_name="guild_scam_image_hash")
    op.drop_table("guild_scam_image_hash")
    op.drop_index("ix_scam_image_hash_phash", table_name="scam_image_hash")
    op.drop_table("scam_image_hash")
