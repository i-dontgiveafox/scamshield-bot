from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from bot.db.models import Action
from bot.db.services import (
    add_allowlist,
    get_or_create_guild_config,
    remove_allowlist,
    set_action,
    set_alert_channel,
    set_dm_recovery,
)
from bot.db.session import session_scope

logger = logging.getLogger(__name__)


@app_commands.default_permissions(manage_guild=True)
@app_commands.guild_only()
class ScamShieldCommands(app_commands.Group):
    """/scamshield ... — server moderation commands.

    All commands require Manage Server. Discord enforces this via the
    `default_permissions` flag on the group.
    """

    def __init__(self) -> None:
        super().__init__(
            name="scamshield",
            description="ScamShield anti-scam configuration",
        )

    @app_commands.command(
        name="action",
        description="What to do when ScamShield catches someone.",
    )
    @app_commands.choices(
        choice=[
            app_commands.Choice(name="Timeout 24h + delete + alert", value=Action.TIMEOUT.value),
            app_commands.Choice(
                name="Quarantine (strip posting + alert)", value=Action.QUARANTINE.value
            ),
            app_commands.Choice(name="Kick + alert", value=Action.KICK.value),
            app_commands.Choice(name="Ban + delete 24h + alert", value=Action.BAN.value),
            app_commands.Choice(
                name="Alert mods only (don't punish)", value=Action.ALERT_ONLY.value
            ),
        ]
    )
    async def action_cmd(
        self,
        interaction: discord.Interaction,
        choice: app_commands.Choice[str],
    ) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message(
                "This command only works in a server.", ephemeral=True
            )
            return
        async with session_scope() as session:
            await set_action(session, interaction.guild_id, Action(choice.value))
        await interaction.response.send_message(
            f"Default action set to `{choice.value}`.", ephemeral=True
        )

    @app_commands.command(
        name="alerts",
        description="Where ScamShield posts trigger alerts.",
    )
    async def alerts_cmd(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel,
    ) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message(
                "This command only works in a server.", ephemeral=True
            )
            return
        async with session_scope() as session:
            await set_alert_channel(session, interaction.guild_id, channel.id)
        await interaction.response.send_message(
            f"Alerts will go to {channel.mention}.", ephemeral=True
        )

    @app_commands.command(
        name="allow",
        description="Allowlist a user — they bypass ScamShield checks.",
    )
    async def allow_cmd(
        self,
        interaction: discord.Interaction,
        user: discord.User,
    ) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message(
                "This command only works in a server.", ephemeral=True
            )
            return
        async with session_scope() as session:
            added = await add_allowlist(session, interaction.guild_id, user.id)
        msg = (
            f"{user.mention} added to the allowlist."
            if added
            else f"{user.mention} is already on the allowlist."
        )
        await interaction.response.send_message(msg, ephemeral=True)

    @app_commands.command(
        name="deny",
        description="Remove a user from the allowlist.",
    )
    async def deny_cmd(
        self,
        interaction: discord.Interaction,
        user: discord.User,
    ) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message(
                "This command only works in a server.", ephemeral=True
            )
            return
        async with session_scope() as session:
            removed = await remove_allowlist(session, interaction.guild_id, user.id)
        msg = (
            f"{user.mention} removed from the allowlist."
            if removed
            else f"{user.mention} was not on the allowlist."
        )
        await interaction.response.send_message(msg, ephemeral=True)

    @app_commands.command(
        name="recovery-dm",
        description="Toggle the recovery DM ScamShield sends to actioned users.",
    )
    @app_commands.choices(
        toggle=[
            app_commands.Choice(name="On", value="on"),
            app_commands.Choice(name="Off", value="off"),
        ]
    )
    async def recovery_dm_cmd(
        self,
        interaction: discord.Interaction,
        toggle: app_commands.Choice[str],
    ) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message(
                "This command only works in a server.", ephemeral=True
            )
            return
        enabled = toggle.value == "on"
        async with session_scope() as session:
            await set_dm_recovery(session, interaction.guild_id, enabled)
        await interaction.response.send_message(
            f"Recovery DM is now **{'on' if enabled else 'off'}**.", ephemeral=True
        )

    @app_commands.command(
        name="status",
        description="Show ScamShield's current settings.",
    )
    async def status_cmd(self, interaction: discord.Interaction) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message(
                "This command only works in a server.", ephemeral=True
            )
            return
        async with session_scope() as session:
            cfg = await get_or_create_guild_config(session, interaction.guild_id)
            cfg_action = cfg.action
            cfg_alert = cfg.alert_channel_id
            cfg_premium = cfg.is_premium
            cfg_dm = cfg.dm_recovery_enabled
            cfg_timeout = cfg.timeout_minutes

        alert_str = (
            f"<#{cfg_alert}>" if cfg_alert else "*not set — please set with /scamshield alerts*"
        )
        embed = discord.Embed(
            title="ScamShield status",
            color=discord.Color.blurple(),
        )
        embed.add_field(name="Action", value=f"`{cfg_action}`", inline=True)
        embed.add_field(name="Timeout", value=f"{cfg_timeout} min", inline=True)
        embed.add_field(name="Alert channel", value=alert_str, inline=False)
        embed.add_field(name="Recovery DM", value="on" if cfg_dm else "off", inline=True)
        embed.add_field(
            name="Premium",
            value="✓ active" if cfg_premium else "free tier",
            inline=True,
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(
        name="premium",
        description="Upgrade to ScamShield Premium.",
    )
    async def premium_cmd(self, interaction: discord.Interaction) -> None:
        msg = (
            "**ScamShield Premium** unlocks:\n"
            "• Global scam-image fingerprint database\n"
            "• Image-text OCR detection\n"
            "• Web dashboard\n"
            "• Custom recovery DM\n"
            "• Custom phrase blocklists\n\n"
            "Premium is launching soon — subscribe inside Discord when the SKU is live."
        )
        await interaction.response.send_message(msg, ephemeral=True)


class ConfigCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.bot.tree.add_command(ScamShieldCommands())


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(ConfigCog(bot))
