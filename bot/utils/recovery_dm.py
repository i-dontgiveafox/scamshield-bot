from __future__ import annotations

import logging

import discord

logger = logging.getLogger(__name__)

DEFAULT_TEMPLATE = (
    "Hey — your Discord account just posted suspected scam content in **{guild_name}** "
    "and has been actioned by the server's anti-scam protection. This is almost always a "
    "sign that your account has been compromised. To secure it:\n\n"
    "1. Change your Discord password right now.\n"
    "2. Enable 2FA: User Settings → My Account → Enable Two-Factor Auth.\n"
    "3. Log out every device: User Settings → Devices → Log Out All Known Devices.\n"
    "4. Check User Settings → Authorized Apps and revoke anything you don't recognise.\n"
    "5. Scan your computer with up-to-date antivirus.\n\n"
    "If you believe this was a mistake, contact a moderator in the server.\n"
    "— ScamShield"
)


def render_template(template: str | None, *, guild_name: str) -> str:
    return (template or DEFAULT_TEMPLATE).format(guild_name=guild_name)


async def send_recovery_dm(
    user: discord.User | discord.Member,
    *,
    guild_name: str,
    template: str | None = None,
) -> bool:
    """Best-effort DM. Returns True if delivered, False if user has DMs closed
    or any other Discord-side failure occurs. Never raises into the caller."""
    body = render_template(template, guild_name=guild_name)
    try:
        await user.send(body)
        return True
    except discord.Forbidden:
        return False
    except discord.HTTPException as exc:
        logger.warning("Recovery DM HTTPException for user %s: %s", user.id, exc)
        return False
