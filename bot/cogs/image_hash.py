from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import discord
from discord.ext import commands

from bot.db.models import TriggerType
from bot.db.services import (
    get_or_create_guild_config,
    is_allowlisted,
    list_global_hashes,
    list_guild_hashes,
)
from bot.db.session import session_scope
from bot.utils.image_pipeline import (
    compute_phash,
    download_image_bytes,
    is_match,
)

if TYPE_CHECKING:
    from bot.cogs.actions import Actions

logger = logging.getLogger(__name__)


class ImageHash(commands.Cog):
    """Image fingerprint check — runs on every image attachment, regardless
    of cross-channel pattern or other signals.

    Flow:
        1. Read message attachments
        2. Download bytes (sandboxed: 5MB cap, 4096px cap, image/* only)
        3. Compute pHash
        4. Compare against guild's per-server hashes (free + premium)
        5. Compare against global hash DB (premium only)
        6. On match → dispatch action via Actions cog

    The hash check has zero marginal cost so it always runs, even on
    allowlisted users (with force_alert_only=True so they never get
    auto-punished — that's the allowlist semantic).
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

        for attachment in message.attachments:
            if not (attachment.content_type or "").startswith("image/"):
                continue
            await self._check_attachment(message, attachment)

    async def _check_attachment(
        self, message: discord.Message, attachment: discord.Attachment
    ) -> None:
        assert message.guild is not None
        assert isinstance(message.author, discord.Member)

        buf = await download_image_bytes(attachment.url, content_type=attachment.content_type)
        if buf is None:
            return

        phash = await compute_phash(buf)
        if phash is None:
            return

        async with session_scope() as session:
            cfg = await get_or_create_guild_config(session, message.guild.id)
            allowlisted = await is_allowlisted(session, message.guild.id, message.author.id)
            threshold = cfg.hamming_threshold
            is_premium = cfg.is_premium

            guild_hashes = await list_guild_hashes(session, message.guild.id)
            global_hashes = await list_global_hashes(session) if is_premium else []

        match_label: str | None = None
        match_source: str | None = None
        for row in guild_hashes:
            if is_match(phash, row.phash, threshold):
                match_label = row.label or row.phash
                match_source = "guild_db"
                break

        if match_source is None:
            for row in global_hashes:
                if is_match(phash, row.phash, threshold):
                    match_label = row.label or row.phash
                    match_source = "global_db"
                    break

        if match_source is None:
            return

        actions: Actions | None = self.bot.get_cog("Actions")  # type: ignore[assignment]
        if actions is None:
            logger.error("Actions cog not loaded; cannot dispatch image hash hit")
            return

        evidence = {
            "image_url": attachment.url,
            "phash": phash,
            "match_label": match_label,
            "match_source": match_source,
            "trigger_message_id": message.id,
            "trigger_channel_id": message.channel.id,
            "message_ids": [(message.channel.id, message.id)],
            "allowlisted": allowlisted,
        }

        try:
            await actions.dispatch_action(
                message.guild,
                message.author,
                TriggerType.IMAGE_HASH_MATCH,
                evidence,
                force_alert_only=allowlisted,
            )
        except Exception:
            logger.exception(
                "dispatch_action failed for hash hit, user %s guild %s",
                message.author.id,
                message.guild.id,
            )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(ImageHash(bot))
