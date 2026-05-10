from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Any

import discord
from discord.ext import commands

from bot.db.models import Action, GuildConfig, TriggerType
from bot.db.services import get_or_create_guild_config, log_event
from bot.db.session import session_scope
from bot.utils.recovery_dm import send_recovery_dm
from bot.utils.risk_profile import build_risk_profile, summarise_risk_profile

logger = logging.getLogger(__name__)

QUARANTINE_ROLE_NAME = "ScamShield Quarantine"


class Actions(commands.Cog):
    """Single chokepoint for every punishment ScamShield issues.

    All detection paths (cross-channel, image hash in Phase 2, OCR in Phase 3)
    funnel through dispatch_action so the audit log, recovery DM, and mod
    alert behaviour stay consistent.
    """

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self._background_tasks: set[asyncio.Task[None]] = set()

    async def dispatch_action(
        self,
        guild: discord.Guild,
        member: discord.Member,
        trigger: TriggerType,
        evidence: dict[str, Any],
        *,
        force_alert_only: bool = False,
    ) -> None:
        async with session_scope() as session:
            cfg = await get_or_create_guild_config(session, guild.id)
            cfg_snapshot = _snapshot(cfg)
        if force_alert_only:
            cfg_snapshot["action"] = Action.ALERT_ONLY.value
            evidence = {**evidence, "force_alert_only": True}

        profile = build_risk_profile(member)

        if cfg_snapshot["dm_recovery_enabled"]:
            task = asyncio.create_task(
                self._safe_send_dm(
                    member,
                    guild_name=guild.name,
                    template=cfg_snapshot["recovery_dm_template"],
                ),
                name=f"scamshield-dm-{member.id}",
            )
            self._background_tasks.add(task)
            task.add_done_callback(self._background_tasks.discard)

        action_taken, action_error = await self._execute_action(
            guild, member, cfg_snapshot, trigger
        )

        deleted = await self._delete_evidence_messages(guild, evidence.get("message_ids", []) or [])

        await self._post_mod_alert(
            guild,
            member,
            trigger,
            evidence,
            profile,
            action_taken,
            cfg_snapshot,
            deleted,
            action_error,
        )

        async with session_scope() as session:
            await log_event(
                session,
                guild.id,
                member.id,
                trigger,
                action_taken,
                {
                    **evidence,
                    "risk_profile": profile,
                    "deleted_message_count": deleted,
                    "action_error": action_error,
                },
            )

    async def _execute_action(
        self,
        guild: discord.Guild,
        member: discord.Member,
        cfg: dict[str, Any],
        trigger: TriggerType,
    ) -> tuple[str, str | None]:
        action = cfg["action"]
        reason = f"ScamShield: {trigger.value}"
        try:
            if action == Action.TIMEOUT.value:
                until = timedelta(minutes=cfg["timeout_minutes"])
                await member.timeout(until, reason=reason)
            elif action == Action.QUARANTINE.value:
                role = await self._ensure_quarantine_role(guild, cfg)
                if role is not None:
                    await member.add_roles(role, reason=reason)
                else:
                    return "alert-only-no-role", "could not create quarantine role"
            elif action == Action.KICK.value:
                await member.kick(reason=reason)
            elif action == Action.BAN.value:
                await member.ban(reason=reason, delete_message_seconds=86400)
            elif action == Action.ALERT_ONLY.value:
                pass
            else:
                return "alert-only-unknown", f"unknown action {action!r}"
        except discord.Forbidden:
            return "alert-only-forbidden", "missing Discord permissions"
        except discord.HTTPException as exc:
            return "alert-only-http", f"HTTP {exc.status}"
        return action, None

    async def _ensure_quarantine_role(
        self, guild: discord.Guild, cfg: dict[str, Any]
    ) -> discord.Role | None:
        role_id = cfg.get("quarantine_role_id")
        if role_id:
            existing = guild.get_role(role_id)
            if existing is not None:
                return existing

        existing_by_name = discord.utils.get(guild.roles, name=QUARANTINE_ROLE_NAME)
        if existing_by_name is not None:
            return existing_by_name

        try:
            role = await guild.create_role(
                name=QUARANTINE_ROLE_NAME,
                reason="ScamShield: quarantine role",
                permissions=discord.Permissions.none(),
            )
        except discord.Forbidden:
            return None
        except discord.HTTPException:
            return None

        for channel in guild.channels:
            if not isinstance(
                channel,
                discord.TextChannel | discord.VoiceChannel | discord.ForumChannel,
            ):
                continue
            try:
                await channel.set_permissions(
                    role,
                    send_messages=False,
                    add_reactions=False,
                    speak=False,
                    send_messages_in_threads=False,
                    create_public_threads=False,
                    create_private_threads=False,
                    reason="ScamShield: quarantine role",
                )
            except (discord.Forbidden, discord.HTTPException):
                continue

        async with session_scope() as session:
            stored = await get_or_create_guild_config(session, guild.id)
            stored.quarantine_role_id = role.id

        return role

    async def _delete_evidence_messages(
        self, guild: discord.Guild, message_ids: list[tuple[int, int]]
    ) -> int:
        """message_ids is a list of (channel_id, message_id) tuples."""
        if not message_ids:
            return 0
        deleted = 0
        for entry in message_ids:
            try:
                channel_id, msg_id = entry
            except (TypeError, ValueError):
                continue
            channel = guild.get_channel(channel_id)
            if not isinstance(channel, discord.abc.Messageable):
                continue
            try:
                msg = await channel.fetch_message(msg_id)
                await msg.delete()
                deleted += 1
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                continue
        return deleted

    async def _safe_send_dm(
        self,
        user: discord.User | discord.Member,
        *,
        guild_name: str,
        template: str | None,
    ) -> None:
        try:
            await send_recovery_dm(user, guild_name=guild_name, template=template)
        except Exception:
            logger.exception("Recovery DM task failed for user %s", user.id)

    async def _post_mod_alert(
        self,
        guild: discord.Guild,
        member: discord.Member,
        trigger: TriggerType,
        evidence: dict[str, Any],
        profile: dict[str, Any],
        action_taken: str,
        cfg: dict[str, Any],
        deleted_count: int,
        action_error: str | None,
    ) -> None:
        channel_id = cfg.get("alert_channel_id")
        if not channel_id:
            return
        channel = guild.get_channel(channel_id)
        if not isinstance(channel, discord.TextChannel):
            return

        title = "ScamShield trigger"
        if evidence.get("force_alert_only"):
            title = "⚠️ ALLOWLISTED USER FLAGGED — likely compromised"

        embed = discord.Embed(
            title=title,
            description=(
                f"**Trigger:** {trigger.value}\n"
                f"**Action:** `{action_taken}`"
                + (f" — {action_error}" if action_error else "")
                + f"\n**Messages deleted:** {deleted_count}"
            ),
            color=discord.Color.red()
            if evidence.get("force_alert_only")
            else (
                discord.Color.orange()
                if action_taken.startswith("alert-only")
                else discord.Color.red()
            ),
        )
        embed.set_author(
            name=f"{member} ({member.id})",
            icon_url=member.display_avatar.url if member.display_avatar else None,
        )
        embed.add_field(
            name="Profile", value=summarise_risk_profile(profile) or "n/a", inline=False
        )

        channel_ids = evidence.get("channel_ids") or []
        if channel_ids:
            embed.add_field(
                name="Channels in burst",
                value=" ".join(f"<#{cid}>" for cid in channel_ids[:10]),
                inline=False,
            )
        if cfg["dm_recovery_enabled"]:
            embed.set_footer(text="Recovery DM sent to user")

        try:
            await channel.send(embed=embed)
        except (discord.Forbidden, discord.HTTPException):
            logger.warning("Could not post alert in %s", channel_id)


def _snapshot(cfg: GuildConfig) -> dict[str, Any]:
    return {
        "action": cfg.action,
        "alert_channel_id": cfg.alert_channel_id,
        "quarantine_role_id": cfg.quarantine_role_id,
        "is_premium": cfg.is_premium,
        "hamming_threshold": cfg.hamming_threshold,
        "timeout_minutes": cfg.timeout_minutes,
        "dm_recovery_enabled": cfg.dm_recovery_enabled,
        "recovery_dm_template": cfg.recovery_dm_template,
    }


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Actions(bot))
