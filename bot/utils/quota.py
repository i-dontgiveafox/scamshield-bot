from __future__ import annotations

from dataclasses import dataclass

from bot.config import load_settings
from bot.db.services import get_or_create_guild_config, get_usage_for_month
from bot.db.session import session_scope


@dataclass(frozen=True)
class QuotaState:
    used: int
    limit: int  # -1 = unlimited
    is_premium: bool
    is_premium_ai: bool

    @property
    def remaining(self) -> int:
        if self.limit < 0:
            return 1_000_000_000
        return max(0, self.limit - self.used)

    @property
    def has_credit(self) -> bool:
        return self.limit < 0 or self.used < self.limit


async def get_quota_state(guild_id: int) -> QuotaState:
    s = load_settings()
    async with session_scope() as session:
        cfg = await get_or_create_guild_config(session, guild_id)
        used = await get_usage_for_month(session, guild_id)

    is_premium = cfg.is_premium
    # Premium AI tier could be a future flag; for now treat is_premium with
    # PREMIUM_AI_TIER_CREDITS == -1 environment as the unlimited case.
    is_premium_ai = is_premium and s.premium_ai_tier_credits < 0

    if is_premium_ai:
        limit = s.premium_ai_tier_credits  # -1 = unlimited
    elif is_premium:
        limit = s.premium_tier_credits
    else:
        limit = s.free_tier_credits

    return QuotaState(
        used=used,
        limit=limit,
        is_premium=is_premium,
        is_premium_ai=is_premium_ai,
    )
