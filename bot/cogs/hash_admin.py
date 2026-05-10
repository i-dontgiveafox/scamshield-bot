from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from bot.config import load_settings
from bot.db.services import (
    add_global_hash,
    add_guild_hash,
    add_pending_report,
    get_or_create_guild_config,
    list_pending_reports,
    update_pending_status,
)
from bot.db.session import session_scope
from bot.utils.image_pipeline import compute_phash, download_image_bytes

logger = logging.getLogger(__name__)


@app_commands.guild_only()
class HashCommands(app_commands.Group):
    """Image-hash submission and admin commands."""

    def __init__(self) -> None:
        super().__init__(name="scamhash", description="Scam image hash management")

    @app_commands.command(
        name="report",
        description="Report an image as a scam (reply with the link or attach it).",
    )
    @app_commands.default_permissions(manage_messages=True)
    async def report(
        self,
        interaction: discord.Interaction,
        image_url: str,
        label: str | None = None,
    ) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message(
                "This command only works in a server.", ephemeral=True
            )
            return
        await interaction.response.defer(ephemeral=True, thinking=True)

        buf = await download_image_bytes(image_url)
        if buf is None:
            await interaction.followup.send(
                "Couldn't download that image (too large, wrong type, or unreachable).",
                ephemeral=True,
            )
            return
        phash = await compute_phash(buf)
        if phash is None:
            await interaction.followup.send("Couldn't fingerprint that image.", ephemeral=True)
            return

        async with session_scope() as session:
            await add_guild_hash(session, guild_id=interaction.guild_id, phash=phash, label=label)
            await add_pending_report(
                session,
                guild_id=interaction.guild_id,
                reporter_user_id=interaction.user.id,
                phash=phash,
                image_url=image_url,
                note=label,
            )
        await interaction.followup.send(
            f"Logged. This image is now flagged in **this server's** hash list "
            f"(label: `{label or phash[:8]}`). Submitted to global review queue — "
            f"approved hashes protect every Premium server on ScamShield.",
            ephemeral=True,
        )

    @app_commands.command(
        name="queue",
        description="(Bot owner only) Show pending global hash submissions.",
    )
    async def queue(self, interaction: discord.Interaction) -> None:
        owner_id = load_settings().owner_user_id
        if owner_id is None or interaction.user.id != owner_id:
            await interaction.response.send_message("Owner-only command.", ephemeral=True)
            return

        async with session_scope() as session:
            pending = await list_pending_reports(session)

        if not pending:
            await interaction.response.send_message("No pending submissions.", ephemeral=True)
            return

        lines = [
            f"`#{r.id}` — guild `{r.guild_id}` — `{r.phash[:12]}…` — {r.note or '(no label)'}\n  {r.image_url}"
            for r in pending[:10]
        ]
        await interaction.response.send_message(
            "**Pending hash submissions:**\n"
            + "\n".join(lines)
            + "\n\nApprove with `/scamhash approve <id>` or reject with `/scamhash reject <id>`.",
            ephemeral=True,
        )

    @app_commands.command(
        name="approve",
        description="(Bot owner only) Approve a pending submission into the global DB.",
    )
    async def approve(self, interaction: discord.Interaction, report_id: int) -> None:
        owner_id = load_settings().owner_user_id
        if owner_id is None or interaction.user.id != owner_id:
            await interaction.response.send_message("Owner-only command.", ephemeral=True)
            return

        async with session_scope() as session:
            pending = await list_pending_reports(session, limit=1000)
            row = next((r for r in pending if r.id == report_id), None)
            if row is None:
                await interaction.response.send_message(
                    f"No pending report with id {report_id}.", ephemeral=True
                )
                return
            added = await add_global_hash(
                session,
                phash=row.phash,
                label=row.note,
                submitted_by_guild_id=row.guild_id,
                approved_by_user_id=interaction.user.id,
            )
            await update_pending_status(session, report_id=report_id, status="approved")

        msg = (
            "Approved into global DB."
            if added
            else "Hash already in global DB; report marked approved."
        )
        await interaction.response.send_message(msg, ephemeral=True)

    @app_commands.command(
        name="reject",
        description="(Bot owner only) Reject a pending submission.",
    )
    async def reject(self, interaction: discord.Interaction, report_id: int) -> None:
        owner_id = load_settings().owner_user_id
        if owner_id is None or interaction.user.id != owner_id:
            await interaction.response.send_message("Owner-only command.", ephemeral=True)
            return

        async with session_scope() as session:
            row = await update_pending_status(session, report_id=report_id, status="rejected")
        if row is None:
            await interaction.response.send_message(
                f"No report with id {report_id}.", ephemeral=True
            )
            return
        await interaction.response.send_message(f"Report {report_id} rejected.", ephemeral=True)


class HashAdminCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.bot.tree.add_command(HashCommands())

    async def cog_unload(self) -> None:
        self.bot.tree.remove_command("scamhash")


async def setup(bot: commands.Bot) -> None:
    # Soft import sanity check — the config module is referenced for owner ID
    _ = get_or_create_guild_config
    await bot.add_cog(HashAdminCog(bot))
