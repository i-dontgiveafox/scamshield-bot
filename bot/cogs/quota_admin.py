from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from bot.db.services import (
    add_phrase,
    list_phrases,
    remove_phrase,
)
from bot.db.session import session_scope
from bot.utils.quota import get_quota_state


@app_commands.guild_only()
class QuotaCommands(app_commands.Group):
    """Image-scan usage commands."""

    def __init__(self) -> None:
        super().__init__(name="scamquota", description="Image-scan usage")

    @app_commands.command(
        name="usage",
        description="Show this server's image-scan credits used this month.",
    )
    async def usage(self, interaction: discord.Interaction) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message("Server-only.", ephemeral=True)
            return
        state = await get_quota_state(interaction.guild_id)

        tier = (
            "Premium AI (unlimited)"
            if state.is_premium_ai
            else ("Premium" if state.is_premium else "Free")
        )
        if state.limit < 0:
            value = f"{state.used} used (unlimited)"
        else:
            value = f"{state.used} / {state.limit} used"

        embed = discord.Embed(
            title="ScamShield image-scan usage",
            color=discord.Color.blurple(),
        )
        embed.add_field(name="Tier", value=tier, inline=True)
        embed.add_field(name="This month", value=value, inline=True)
        embed.add_field(
            name="Resets",
            value="1st of next month (UTC)",
            inline=False,
        )
        if not state.has_credit:
            embed.add_field(
                name="Out of credit",
                value=(
                    "Image scanning is paused for this month. Run `/scamshield premium` to upgrade."
                ),
                inline=False,
            )
        await interaction.response.send_message(embed=embed, ephemeral=True)


@app_commands.default_permissions(manage_guild=True)
@app_commands.guild_only()
class PhrasesCommands(app_commands.Group):
    """Per-server scam-phrase blocklist (premium)."""

    def __init__(self) -> None:
        super().__init__(name="scamphrases", description="Custom OCR phrase blocklist")

    @app_commands.command(name="list", description="Show the active phrase list.")
    async def list_cmd(self, interaction: discord.Interaction) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message("Server-only.", ephemeral=True)
            return
        async with session_scope() as session:
            rows = await list_phrases(session, interaction.guild_id)
        if not rows:
            await interaction.response.send_message("No phrases configured.", ephemeral=True)
            return
        lines = [
            f"`#{r.id}` — {r.phrase}{' (regex)' if r.is_regex else ''}"
            f"{' [global]' if r.guild_id is None else ''}"
            for r in rows
        ]
        await interaction.response.send_message(
            "**Active phrases:**\n" + "\n".join(lines)[:1900], ephemeral=True
        )

    @app_commands.command(name="add", description="Add a phrase to your server's blocklist.")
    async def add_cmd(self, interaction: discord.Interaction, phrase: str) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message("Server-only.", ephemeral=True)
            return
        async with session_scope() as session:
            await add_phrase(session, guild_id=interaction.guild_id, phrase=phrase)
        await interaction.response.send_message(f"Added: `{phrase}`", ephemeral=True)

    @app_commands.command(name="remove", description="Remove a phrase by id.")
    async def remove_cmd(self, interaction: discord.Interaction, phrase_id: int) -> None:
        async with session_scope() as session:
            removed = await remove_phrase(session, phrase_id=phrase_id)
        msg = "Removed." if removed else f"No phrase with id {phrase_id}."
        await interaction.response.send_message(msg, ephemeral=True)


class QuotaAdminCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.bot.tree.add_command(QuotaCommands())
        self.bot.tree.add_command(PhrasesCommands())

    async def cog_unload(self) -> None:
        self.bot.tree.remove_command("scamquota")
        self.bot.tree.remove_command("scamphrases")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(QuotaAdminCog(bot))
