from __future__ import annotations

import logging

from bot.config import load_settings
from bot.db.services import (
    add_global_spend_cents,
    get_global_spend,
    set_ai_disabled,
)
from bot.db.session import session_scope

logger = logging.getLogger(__name__)


async def is_ai_globally_enabled() -> bool:
    s = load_settings()
    if s.openai_api_key is None:
        return False
    async with session_scope() as session:
        spend = await get_global_spend(session)
        return not spend.ai_disabled


async def record_spend_and_check(cents: int) -> bool:
    """Add cents to this month's spend; if we now exceed the cap, flip the
    global ai_disabled flag and return False. Returns True if AI is still
    available after this charge."""
    s = load_settings()
    cap_cents = int(s.monthly_spend_cap_usd * 100)

    async with session_scope() as session:
        row = await add_global_spend_cents(session, cents)
        if cap_cents > 0 and row.cents_spent >= cap_cents and not row.ai_disabled:
            await set_ai_disabled(session, True)
            logger.warning(
                "Monthly OpenAI spend cap reached: $%.2f / $%.2f. AI vision DISABLED until next month.",
                row.cents_spent / 100,
                cap_cents / 100,
            )
            return False
        return not row.ai_disabled
