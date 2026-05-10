from __future__ import annotations

from collections.abc import Awaitable, Callable
from functools import wraps

import discord
from discord import app_commands

from bot.db.services import get_or_create_guild_config
from bot.db.session import session_scope


async def is_guild_premium(guild_id: int) -> bool:
    async with session_scope() as session:
        cfg = await get_or_create_guild_config(session, guild_id)
        return cfg.is_premium


def requires_premium[**P, T](
    func: Callable[P, Awaitable[T]],
) -> Callable[P, Awaitable[T | None]]:
    """Decorator for app_commands that gates a command behind guild Premium.

    Use on methods that take `(self, interaction, ...)`. The decorator inspects
    `interaction.guild_id` and short-circuits with a friendly upsell if the
    guild is not subscribed to the Premium SKU.
    """

    @wraps(func)
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> T | None:
        interaction: discord.Interaction | None = next(
            (a for a in args if isinstance(a, discord.Interaction)), None
        )
        if interaction is None or interaction.guild_id is None:
            return await func(*args, **kwargs)

        if await is_guild_premium(interaction.guild_id):
            return await func(*args, **kwargs)

        msg = (
            "This is a ScamShield Premium feature. "
            "Run `/scamshield premium` to subscribe and unlock it."
        )
        if interaction.response.is_done():
            await interaction.followup.send(msg, ephemeral=True)
        else:
            await interaction.response.send_message(msg, ephemeral=True)
        return None

    return wrapper  # type: ignore[return-value]


async def premium_check_for_listener(guild_id: int | None) -> bool:
    """Cheap helper for non-command listeners (image hash, OCR) to check
    premium status before doing expensive work."""
    if guild_id is None:
        return False
    return await is_guild_premium(guild_id)


__all__ = ["is_guild_premium", "premium_check_for_listener", "requires_premium"]


# Re-exported for type checkers that want to see app_commands referenced
_ = app_commands
