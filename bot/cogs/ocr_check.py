from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import discord
from discord.ext import commands
from rapidfuzz import fuzz

from bot.db.models import TriggerType
from bot.db.services import (
    get_or_create_guild_config,
    increment_usage,
    is_allowlisted,
    list_phrases,
)
from bot.db.session import session_scope
from bot.utils.image_pipeline import compute_phash, download_image_bytes
from bot.utils.ocr import extract_text
from bot.utils.quota import get_quota_state

if TYPE_CHECKING:
    from bot.cogs.actions import Actions

logger = logging.getLogger(__name__)

FUZZ_THRESHOLD = 88


class OcrCheck(commands.Cog):
    """OCR pass — extracts text from images, fuzz-matches against a phrase
    blocklist. Costs CPU not API dollars, but credits are still consumed
    (counts toward the same monthly quota as AI vision).
    """

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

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

        # Gate: only run OCR if context is suspicious (cheaply detectable signals)
        if not await self._should_run_ocr(message):
            return

        for attachment in message.attachments:
            if not (attachment.content_type or "").startswith("image/"):
                continue
            await self._check_attachment(message, attachment)

    async def _should_run_ocr(self, message: discord.Message) -> bool:
        if message.mention_everyone:
            return True
        if message.guild is None or not isinstance(message.author, discord.Member):
            return False

        # Newly joined member?
        joined = message.author.joined_at
        if joined is not None:
            from datetime import UTC, datetime, timedelta

            if datetime.now(UTC) - joined < timedelta(days=7):
                return True

        # Allow the GuildConfig to opt into "scan all images"  — gate to be
        # added in dashboard. For now, conservative default: only suspicious
        # contexts.
        return False

    async def _check_attachment(
        self, message: discord.Message, attachment: discord.Attachment
    ) -> None:
        assert message.guild is not None
        assert isinstance(message.author, discord.Member)

        # Quota check — bail before downloading if no credit
        quota = await get_quota_state(message.guild.id)
        if not quota.has_credit:
            return

        buf = await download_image_bytes(attachment.url, content_type=attachment.content_type)
        if buf is None:
            return

        text_lines = await extract_text(buf)
        if not text_lines:
            # Charge credit even on empty result — we did the work
            async with session_scope() as session:
                await increment_usage(session, message.guild.id)
            return

        async with session_scope() as session:
            await get_or_create_guild_config(session, message.guild.id)
            allowlisted = await is_allowlisted(session, message.guild.id, message.author.id)
            phrases = await list_phrases(session, message.guild.id)
            await increment_usage(session, message.guild.id)

        joined = " ".join(text_lines).lower()
        matched_phrase: str | None = None
        for phrase_row in phrases:
            phrase = phrase_row.phrase.lower()
            if not phrase:
                continue
            if phrase in joined:
                matched_phrase = phrase_row.phrase
                break
            score = fuzz.partial_ratio(phrase, joined)
            if score >= FUZZ_THRESHOLD:
                matched_phrase = f"{phrase_row.phrase} (fuzzy {score})"
                break

        if matched_phrase is None:
            return

        actions: Actions | None = self.bot.get_cog("Actions")  # type: ignore[assignment]
        if actions is None:
            return

        phash = await compute_phash(buf)
        evidence = {
            "image_url": attachment.url,
            "ocr_text": joined[:500],
            "matched_phrase": matched_phrase,
            "phash": phash,
            "trigger_message_id": message.id,
            "trigger_channel_id": message.channel.id,
            "message_ids": [(message.channel.id, message.id)],
            "allowlisted": allowlisted,
        }
        try:
            await actions.dispatch_action(
                message.guild,
                message.author,
                TriggerType.OCR_PHRASE_MATCH,
                evidence,
                force_alert_only=allowlisted,
            )
        except Exception:
            logger.exception("OCR dispatch failed")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(OcrCheck(bot))
