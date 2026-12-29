import logging

import discord
from discord import app_commands

logger = logging.getLogger(__name__)


class WidenBot(discord.Client):
    def __init__(self) -> None:
        super().__init__(intents=discord.Intents.default())
        self.tree = app_commands.CommandTree(self)
        self.tree.add_command(ping)

    async def setup_hook(self) -> None:
        """Runs once after login, before the bot starts receiving events."""
        commands = await self.tree.sync()
        logger.info("Synced %d command(s) with Discord", len(commands))

    async def on_ready(self) -> None:
        logger.info("Online as %s in %d server(s)", self.user, len(self.guilds))


@app_commands.command(description="Checks that WidenBot is responding")
async def ping(interaction: discord.Interaction) -> None:
    latency_ms = round(interaction.client.latency * 1000)
    await interaction.response.send_message(f"Pong! ({latency_ms} ms)")
