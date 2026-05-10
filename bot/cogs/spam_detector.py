from __future__ import annotations

import logging

import discord
from discord.ext import commands, tasks

from bot.cogs.actions import Actions
from bot.db.models import TriggerType
from bot.db.services import is_allowlisted
from bot.db.session import session_scope
from bot.utils.rolling_window import RollingWindow

logger = logging.getLogger(__name__)

WINDOW_SECONDS = 30.0
DISTINCT_CHANNEL_THRESHOLD = 3


class SpamDetector(commands.Cog):
    """Cross-channel coordinated-spam detector.

    Trigger condition: same user posts in DISTINCT_CHANNEL_THRESHOLD or more
    distinct channels within WINDOW_SECONDS, where at least one of those
    messages contains @everyone/@here OR an image attachment.
    """

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.window = RollingWindow(window_seconds=WINDOW_SECONDS)
        self._user_message_log: dict[tuple[int, int], list[tuple[int, int]]] = {}
        self._cleanup_task.start()

    async def cog_unload(self) -> None:
        self._cleanup_task.cancel()

    @tasks.loop(seconds=60.0)
    async def _cleanup_task(self) -> None:
        self.window.cleanup()
        cutoff_keys = list(self._user_message_log.keys())
        for key in cutoff_keys:
            if self.window.distinct_channels(*key) == 0:
                self._user_message_log.pop(key, None)

    @_cleanup_task.before_loop
    async def _before_cleanup(self) -> None:
        await self.bot.wait_until_ready()

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot:
            return
        if message.guild is None or not isinstance(message.author, discord.Member):
            return
        if message.author == self.bot.user:
            return

        async with session_scope() as session:
            allowlisted = await is_allowlisted(session, message.guild.id, message.author.id)

        has_image = any(
            (att.content_type or "").startswith("image/") for att in message.attachments
        )
        is_high_signal = message.mention_everyone or has_image

        self.window.record(message.guild.id, message.author.id, message.channel.id)

        log_key = (message.guild.id, message.author.id)
        log = self._user_message_log.setdefault(log_key, [])
        log.append((message.channel.id, message.id))
        if len(log) > 20:
            del log[: len(log) - 20]

        if not is_high_signal:
            return

        distinct = self.window.distinct_channels(message.guild.id, message.author.id)
        if distinct < DISTINCT_CHANNEL_THRESHOLD:
            return

        actions: Actions | None = self.bot.get_cog("Actions")  # type: ignore[assignment]
        if actions is None:
            logger.error("Actions cog not loaded; cannot dispatch")
            return

        evidence = {
            "channel_ids": list(self.window.channel_ids(message.guild.id, message.author.id)),
            "trigger_message_id": message.id,
            "trigger_channel_id": message.channel.id,
            "has_everyone": message.mention_everyone,
            "has_image": has_image,
            "message_ids": log.copy(),
            "allowlisted": allowlisted,
        }

        self.window.reset_user(message.guild.id, message.author.id)
        self._user_message_log.pop(log_key, None)

        try:
            await actions.dispatch_action(
                message.guild,
                message.author,
                TriggerType.CROSS_CHANNEL_SPAM,
                evidence,
                force_alert_only=allowlisted,
            )
        except Exception:
            logger.exception(
                "dispatch_action failed for user %s in guild %s",
                message.author.id,
                message.guild.id,
            )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(SpamDetector(bot))
