"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-05-10
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "guild_config",
        sa.Column("guild_id", sa.BigInteger(), primary_key=True),
        sa.Column("action", sa.String(length=32), nullable=False, server_default="timeout"),
        sa.Column("alert_channel_id", sa.BigInteger(), nullable=True),
        sa.Column("quarantine_role_id", sa.BigInteger(), nullable=True),
        sa.Column("is_premium", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("hamming_threshold", sa.Integer(), nullable=False, server_default="6"),
        sa.Column("timeout_minutes", sa.Integer(), nullable=False, server_default="1440"),
        sa.Column("dm_recovery_enabled", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("recovery_dm_template", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    op.create_table(
        "allowlist",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("guild_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_allowlist_guild_user", "allowlist", ["guild_id", "user_id"], unique=True)

    op.create_table(
        "event",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("guild_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("trigger_type", sa.String(length=32), nullable=False),
        sa.Column("action_taken", sa.String(length=32), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_event_guild_id", "event", ["guild_id"])
    op.create_index("ix_event_user_id", "event", ["user_id"])
    op.create_index("ix_event_created_at", "event", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_event_created_at", table_name="event")
    op.drop_index("ix_event_user_id", table_name="event")
    op.drop_index("ix_event_guild_id", table_name="event")
    op.drop_table("event")
    op.drop_index("ix_allowlist_guild_user", table_name="allowlist")
    op.drop_table("allowlist")
    op.drop_table("guild_config")
