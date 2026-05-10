from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Action(StrEnum):
    TIMEOUT = "timeout"
    QUARANTINE = "quarantine"
    KICK = "kick"
    BAN = "ban"
    ALERT_ONLY = "alert-only"


class TriggerType(StrEnum):
    CROSS_CHANNEL_SPAM = "cross_channel_spam"
    IMAGE_HASH_MATCH = "image_hash_match"
    OCR_PHRASE_MATCH = "ocr_phrase_match"
    AI_VISION_MATCH = "ai_vision_match"


class GuildConfig(Base):
    __tablename__ = "guild_config"

    guild_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    action: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=Action.TIMEOUT.value,
        server_default=Action.TIMEOUT.value,
    )
    alert_channel_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    quarantine_role_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    is_premium: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="0"
    )
    hamming_threshold: Mapped[int] = mapped_column(
        Integer, nullable=False, default=6, server_default="6"
    )
    timeout_minutes: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1440, server_default="1440"
    )
    dm_recovery_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="1"
    )
    recovery_dm_template: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class Allowlist(Base):
    __tablename__ = "allowlist"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    guild_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (Index("ix_allowlist_guild_user", "guild_id", "user_id", unique=True),)


class Event(Base):
    __tablename__ = "event"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    guild_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    trigger_type: Mapped[str] = mapped_column(String(32), nullable=False)
    action_taken: Mapped[str] = mapped_column(String(32), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )


class ScamImageHash(Base):
    """Global database of approved scam image fingerprints (premium feature).

    Hash strings are 16-char hex pHash values. Hamming distance comparison
    happens in application code, not SQL.
    """

    __tablename__ = "scam_image_hash"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    phash: Mapped[str] = mapped_column(String(32), nullable=False, unique=True, index=True)
    label: Mapped[str | None] = mapped_column(String(128), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_by_guild_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    approved_by_user_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class GuildScamImageHash(Base):
    """Per-guild scam image hashes — used by free-tier servers that can't
    access the global DB."""

    __tablename__ = "guild_scam_image_hash"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    guild_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    phash: Mapped[str] = mapped_column(String(32), nullable=False)
    label: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        Index("ix_guild_scam_image_hash_guild_phash", "guild_id", "phash", unique=True),
    )


class PendingHashReport(Base):
    """Mod-submitted images awaiting global-DB approval by the bot owner."""

    __tablename__ = "pending_hash_report"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    guild_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    reporter_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    phash: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    image_url: Mapped[str] = mapped_column(Text, nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="pending", server_default="pending"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )


class ScamPhrase(Base):
    """OCR phrase blocklist. Per-guild custom phrases (premium) plus
    rows where guild_id IS NULL form the global default list."""

    __tablename__ = "scam_phrase"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    guild_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    phrase: Mapped[str] = mapped_column(String(256), nullable=False)
    is_regex: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="0"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class UsageQuota(Base):
    """Monthly per-guild usage of paid scan credits (OCR + AI vision).

    Counter is incremented when a deep-scan call actually runs. Resets
    implicitly each month — we just look up by (guild_id, year_month).
    """

    __tablename__ = "usage_quota"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    guild_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    year_month: Mapped[str] = mapped_column(String(7), nullable=False)  # "2026-05"
    credits_used: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (Index("ix_usage_quota_guild_month", "guild_id", "year_month", unique=True),)


class GlobalSpend(Base):
    """Global monthly OpenAI spend tracker (single row per month).

    Used to enforce the bot-wide spend cap so a runaway abuse case can't
    burn the owner's entire OpenAI account.
    """

    __tablename__ = "global_spend"

    year_month: Mapped[str] = mapped_column(String(7), primary_key=True)  # "2026-05"
    cents_spent: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    ai_disabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="0"
    )
    last_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
