from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import discord
from discord.ext import commands

from bot.config import load_settings
from bot.db.models import TriggerType
from bot.db.services import (
    increment_usage,
    is_allowlisted,
)
from bot.db.session import session_scope
from bot.utils.openai_vision import classify_image
from bot.utils.quota import get_quota_state
from bot.utils.rate_limit import TokenBucketPerMinute
from bot.utils.spend_cap import is_ai_globally_enabled, record_spend_and_check

if TYPE_CHECKING:
    from bot.cogs.actions import Actions

logger = logging.getLogger(__name__)

CONFIDENCE_THRESHOLD = 0.7


class AIVision(commands.Cog):
    """AI-vision check — last layer of the image pipeline.

    Only runs when:
      - OpenAI key is configured
      - Global monthly spend cap not yet hit
      - Per-server rate limit not exhausted
      - Per-server monthly credit available
      - Cross-channel pattern OR @everyone OR new account (the OCR gating
        signals — keeps cost in check)
    """

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        s = load_settings()
        self._rate_limiter = TokenBucketPerMinute(max_per_minute=s.ai_rate_limit_per_minute)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot:
            return
        if message.guild is None or not isinstance(message.author, discord.Member):
            return
        if not message.attachments:
            return
        if message.author == self.bot.user:
            return

        if not await self._gate(message):
            return
        if not await is_ai_globally_enabled():
            return
        if not self._rate_limiter.try_acquire(message.guild.id):
            return

        for attachment in message.attachments:
            if not (attachment.content_type or "").startswith("image/"):
                continue
            await self._classify_and_act(message, attachment)
            break  # one classification per message; don't blow budget on multi-image

    async def _gate(self, message: discord.Message) -> bool:
        # Same gate as OCR — only run on suspicious context
        if message.mention_everyone:
            return True
        from datetime import UTC, datetime, timedelta

        if message.guild is None or not isinstance(message.author, discord.Member):
            return False
        joined = message.author.joined_at
        return joined is not None and datetime.now(UTC) - joined < timedelta(days=7)

    async def _classify_and_act(
        self, message: discord.Message, attachment: discord.Attachment
    ) -> None:
        assert message.guild is not None
        assert isinstance(message.author, discord.Member)

        quota = await get_quota_state(message.guild.id)
        if not quota.has_credit:
            return

        verdict = await classify_image(attachment.url)
        if verdict is None:
            return

        # Charge spend + credit even on a "not scam" verdict — we paid for it
        ai_still_on = await record_spend_and_check(verdict.cost_cents)
        async with session_scope() as session:
            await increment_usage(session, message.guild.id)

        if not ai_still_on:
            logger.info("AI globally disabled after this call")

        if not verdict.is_scam or verdict.confidence < CONFIDENCE_THRESHOLD:
            return

        async with session_scope() as session:
            allowlisted = await is_allowlisted(session, message.guild.id, message.author.id)

        actions: Actions | None = self.bot.get_cog("Actions")  # type: ignore[assignment]
        if actions is None:
            return

        evidence = {
            "image_url": attachment.url,
            "ai_category": verdict.category,
            "ai_confidence": verdict.confidence,
            "ai_reason": verdict.reason,
            "trigger_message_id": message.id,
            "trigger_channel_id": message.channel.id,
            "message_ids": [(message.channel.id, message.id)],
            "allowlisted": allowlisted,
        }
        try:
            await actions.dispatch_action(
                message.guild,
                message.author,
                TriggerType.AI_VISION_MATCH,
                evidence,
                force_alert_only=allowlisted,
            )
        except Exception:
            logger.exception("AI dispatch failed")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(AIVision(bot))
