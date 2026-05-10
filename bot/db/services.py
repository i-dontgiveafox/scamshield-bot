from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import delete, select
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import (
    Action,
    Allowlist,
    Event,
    GlobalSpend,
    GuildConfig,
    GuildScamImageHash,
    PendingHashReport,
    ScamImageHash,
    ScamPhrase,
    TriggerType,
    UsageQuota,
)


async def get_or_create_guild_config(session: AsyncSession, guild_id: int) -> GuildConfig:
    cfg = await session.get(GuildConfig, guild_id)
    if cfg is None:
        cfg = GuildConfig(guild_id=guild_id)
        session.add(cfg)
        await session.flush()
    return cfg


async def update_guild_config(session: AsyncSession, guild_id: int, **fields: Any) -> GuildConfig:
    cfg = await get_or_create_guild_config(session, guild_id)
    for key, value in fields.items():
        setattr(cfg, key, value)
    await session.flush()
    return cfg


async def set_action(session: AsyncSession, guild_id: int, action: Action) -> None:
    await update_guild_config(session, guild_id, action=action.value)


async def set_alert_channel(session: AsyncSession, guild_id: int, channel_id: int | None) -> None:
    await update_guild_config(session, guild_id, alert_channel_id=channel_id)


async def set_quarantine_role(session: AsyncSession, guild_id: int, role_id: int | None) -> None:
    await update_guild_config(session, guild_id, quarantine_role_id=role_id)


async def set_premium(session: AsyncSession, guild_id: int, is_premium: bool) -> None:
    await update_guild_config(session, guild_id, is_premium=is_premium)


async def set_dm_recovery(session: AsyncSession, guild_id: int, enabled: bool) -> None:
    await update_guild_config(session, guild_id, dm_recovery_enabled=enabled)


async def is_allowlisted(session: AsyncSession, guild_id: int, user_id: int) -> bool:
    stmt = select(Allowlist.id).where(Allowlist.guild_id == guild_id, Allowlist.user_id == user_id)
    result = await session.execute(stmt)
    return result.scalar_one_or_none() is not None


async def add_allowlist(session: AsyncSession, guild_id: int, user_id: int) -> bool:
    if await is_allowlisted(session, guild_id, user_id):
        return False
    session.add(Allowlist(guild_id=guild_id, user_id=user_id))
    await session.flush()
    return True


async def remove_allowlist(session: AsyncSession, guild_id: int, user_id: int) -> bool:
    stmt = delete(Allowlist).where(Allowlist.guild_id == guild_id, Allowlist.user_id == user_id)
    result = cast(CursorResult[Any], await session.execute(stmt))
    return result.rowcount > 0


async def log_event(
    session: AsyncSession,
    guild_id: int,
    user_id: int,
    trigger: TriggerType,
    action_taken: str,
    payload: dict[str, Any],
) -> Event:
    event = Event(
        guild_id=guild_id,
        user_id=user_id,
        trigger_type=trigger.value,
        action_taken=action_taken,
        payload=payload,
    )
    session.add(event)
    await session.flush()
    return event


# ---------------------------- image hash services ----------------------------


async def list_global_hashes(session: AsyncSession) -> list[ScamImageHash]:
    result = await session.execute(select(ScamImageHash))
    return list(result.scalars())


async def list_guild_hashes(session: AsyncSession, guild_id: int) -> list[GuildScamImageHash]:
    stmt = select(GuildScamImageHash).where(GuildScamImageHash.guild_id == guild_id)
    result = await session.execute(stmt)
    return list(result.scalars())


async def add_global_hash(
    session: AsyncSession,
    *,
    phash: str,
    label: str | None,
    submitted_by_guild_id: int | None,
    approved_by_user_id: int | None,
) -> ScamImageHash | None:
    existing = await session.execute(select(ScamImageHash).where(ScamImageHash.phash == phash))
    if existing.scalar_one_or_none() is not None:
        return None
    hash_row = ScamImageHash(
        phash=phash,
        label=label,
        submitted_by_guild_id=submitted_by_guild_id,
        approved_by_user_id=approved_by_user_id,
    )
    session.add(hash_row)
    await session.flush()
    return hash_row


async def add_guild_hash(
    session: AsyncSession, *, guild_id: int, phash: str, label: str | None
) -> GuildScamImageHash | None:
    existing = await session.execute(
        select(GuildScamImageHash).where(
            GuildScamImageHash.guild_id == guild_id,
            GuildScamImageHash.phash == phash,
        )
    )
    if existing.scalar_one_or_none() is not None:
        return None
    row = GuildScamImageHash(guild_id=guild_id, phash=phash, label=label)
    session.add(row)
    await session.flush()
    return row


async def add_pending_report(
    session: AsyncSession,
    *,
    guild_id: int,
    reporter_user_id: int,
    phash: str,
    image_url: str,
    note: str | None,
) -> PendingHashReport:
    row = PendingHashReport(
        guild_id=guild_id,
        reporter_user_id=reporter_user_id,
        phash=phash,
        image_url=image_url,
        note=note,
    )
    session.add(row)
    await session.flush()
    return row


async def list_pending_reports(
    session: AsyncSession, *, limit: int = 25
) -> list[PendingHashReport]:
    stmt = (
        select(PendingHashReport)
        .where(PendingHashReport.status == "pending")
        .order_by(PendingHashReport.created_at.asc())
        .limit(limit)
    )
    result = await session.execute(stmt)
    return list(result.scalars())


async def update_pending_status(
    session: AsyncSession, *, report_id: int, status: str
) -> PendingHashReport | None:
    row = await session.get(PendingHashReport, report_id)
    if row is None:
        return None
    row.status = status
    await session.flush()
    return row


# ----------------------------- phrase services ------------------------------


async def list_phrases(session: AsyncSession, guild_id: int | None) -> list[ScamPhrase]:
    stmt = select(ScamPhrase).where(
        (ScamPhrase.guild_id == guild_id) | (ScamPhrase.guild_id.is_(None))
    )
    result = await session.execute(stmt)
    return list(result.scalars())


async def add_phrase(
    session: AsyncSession,
    *,
    guild_id: int | None,
    phrase: str,
    is_regex: bool = False,
) -> ScamPhrase:
    row = ScamPhrase(guild_id=guild_id, phrase=phrase, is_regex=is_regex)
    session.add(row)
    await session.flush()
    return row


async def remove_phrase(session: AsyncSession, *, phrase_id: int) -> bool:
    row = await session.get(ScamPhrase, phrase_id)
    if row is None:
        return False
    await session.delete(row)
    await session.flush()
    return True


# ---------------------------- usage quota services ---------------------------


def _current_year_month() -> str:
    now = datetime.now(UTC)
    return f"{now.year:04d}-{now.month:02d}"


async def get_usage_for_month(
    session: AsyncSession, guild_id: int, year_month: str | None = None
) -> int:
    ym = year_month or _current_year_month()
    stmt = select(UsageQuota).where(UsageQuota.guild_id == guild_id, UsageQuota.year_month == ym)
    result = await session.execute(stmt)
    row = result.scalar_one_or_none()
    return row.credits_used if row else 0


async def increment_usage(session: AsyncSession, guild_id: int, *, by: int = 1) -> int:
    ym = _current_year_month()
    stmt = select(UsageQuota).where(UsageQuota.guild_id == guild_id, UsageQuota.year_month == ym)
    result = await session.execute(stmt)
    row = result.scalar_one_or_none()
    if row is None:
        row = UsageQuota(
            guild_id=guild_id,
            year_month=ym,
            credits_used=by,
            last_used_at=datetime.now(UTC),
        )
        session.add(row)
    else:
        row.credits_used += by
        row.last_used_at = datetime.now(UTC)
    await session.flush()
    return row.credits_used


# ----------------------------- global spend ---------------------------------


async def get_global_spend(session: AsyncSession) -> GlobalSpend:
    ym = _current_year_month()
    row = await session.get(GlobalSpend, ym)
    if row is None:
        row = GlobalSpend(year_month=ym)
        session.add(row)
        await session.flush()
    return row


async def add_global_spend_cents(session: AsyncSession, cents: int) -> GlobalSpend:
    row = await get_global_spend(session)
    row.cents_spent += cents
    row.last_updated_at = datetime.now(UTC)
    await session.flush()
    return row


async def set_ai_disabled(session: AsyncSession, disabled: bool) -> None:
    row = await get_global_spend(session)
    row.ai_disabled = disabled
    row.last_updated_at = datetime.now(UTC)
    await session.flush()
