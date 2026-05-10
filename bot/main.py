from __future__ import annotations

import asyncio
import logging
import sys

import discord
from discord.ext import commands

from bot.config import Settings, load_settings
from bot.db.migrate import run_migrations
from bot.db.session import dispose_engine

logger = logging.getLogger(__name__)

COG_EXTENSIONS = (
    "bot.cogs.actions",
    "bot.cogs.spam_detector",
    "bot.cogs.image_hash",
    "bot.cogs.hash_admin",
    "bot.cogs.ocr_check",
    "bot.cogs.ai_vision",
    "bot.cogs.quota_admin",
    "bot.cogs.config",
    "bot.cogs.entitlements_cog",
)


class ScamShield(commands.Bot):
    def __init__(self, settings: Settings) -> None:
        intents = discord.Intents.default()
        intents.members = True
        intents.message_content = True
        intents.guilds = True
        intents.guild_messages = True

        super().__init__(
            command_prefix=commands.when_mentioned,
            intents=intents,
            help_command=None,
            application_id=settings.discord_application_id,
        )
        self._settings = settings

    async def setup_hook(self) -> None:
        for ext in COG_EXTENSIONS:
            await self.load_extension(ext)
            logger.info("Loaded extension %s", ext)

        if self._settings.dev_guild_id:
            guild_obj = discord.Object(id=self._settings.dev_guild_id)
            self.tree.copy_global_to(guild=guild_obj)
            synced = await self.tree.sync(guild=guild_obj)
            logger.info(
                "Synced %d commands to dev guild %s (instant)",
                len(synced),
                self._settings.dev_guild_id,
            )
        else:
            synced = await self.tree.sync()
            logger.info(
                "Synced %d commands globally (Discord may take up to 1h to propagate)",
                len(synced),
            )

    async def on_ready(self) -> None:
        assert self.user is not None
        logger.info(
            "Logged in as %s (id=%s) — in %d guild(s)",
            self.user,
            self.user.id,
            len(self.guilds),
        )


def _configure_logging(level: str) -> None:
    logging.basicConfig(
        level=level.upper(),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        stream=sys.stderr,
    )
    logging.getLogger("discord").setLevel(logging.WARNING)
    logging.getLogger("discord.http").setLevel(logging.WARNING)


async def _main(settings: Settings) -> None:
    await run_migrations()
    from bot.utils.seed_loader import load_seed_images

    added = await load_seed_images()
    if added:
        logger.info("Seed loader added %d initial scam image hashes", added)
    bot = ScamShield(settings)
    try:
        await bot.start(settings.discord_bot_token)
    finally:
        await bot.close()
        await dispose_engine()


def run() -> None:
    settings = load_settings()
    _configure_logging(settings.log_level)
    try:
        asyncio.run(_main(settings))
    except KeyboardInterrupt:
        logger.info("Shutdown requested.")


if __name__ == "__main__":
    run()
