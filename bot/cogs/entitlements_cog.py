from __future__ import annotations

import logging

import discord
from discord.ext import commands
from discord.utils import utcnow

from bot.config import load_settings
from bot.db.services import set_premium
from bot.db.session import session_scope

logger = logging.getLogger(__name__)


class Entitlements(commands.Cog):
    """Listen for Discord Premium App entitlement events and flip the
    `is_premium` flag on the relevant GuildConfig."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self._sku_id = load_settings().premium_sku_id

    def _matches(self, entitlement: discord.Entitlement) -> bool:
        if entitlement.guild_id is None:
            return False
        if self._sku_id is None:
            return True
        return entitlement.sku_id == self._sku_id

    @commands.Cog.listener()
    async def on_entitlement_create(self, entitlement: discord.Entitlement) -> None:
        if not self._matches(entitlement) or entitlement.guild_id is None:
            return
        async with session_scope() as session:
            await set_premium(session, entitlement.guild_id, True)
        logger.info("Premium activated for guild %s", entitlement.guild_id)

    @commands.Cog.listener()
    async def on_entitlement_update(self, entitlement: discord.Entitlement) -> None:
        if not self._matches(entitlement) or entitlement.guild_id is None:
            return
        is_active = entitlement.ends_at is None or entitlement.ends_at > utcnow()
        async with session_scope() as session:
            await set_premium(session, entitlement.guild_id, is_active)
        logger.info(
            "Premium %s for guild %s",
            "renewed" if is_active else "expired",
            entitlement.guild_id,
        )

    @commands.Cog.listener()
    async def on_entitlement_delete(self, entitlement: discord.Entitlement) -> None:
        if entitlement.guild_id is None:
            return
        async with session_scope() as session:
            await set_premium(session, entitlement.guild_id, False)
        logger.info("Premium revoked for guild %s", entitlement.guild_id)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Entitlements(bot))
