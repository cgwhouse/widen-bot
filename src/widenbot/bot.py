import asyncio
import logging
from collections import defaultdict

import discord
from discord import app_commands

from widenbot.player import Player
from widenbot.youtube import YouTubeError, find_song

logger = logging.getLogger(__name__)


class WidenBot(discord.Client):
    def __init__(self) -> None:
        super().__init__(
            intents=discord.Intents.default(),
            # Video titles can contain anything, including @everyone
            allowed_mentions=discord.AllowedMentions.none(),
        )
        self.tree = app_commands.CommandTree(self)
        self.tree.add_command(ping)
        self.tree.add_command(play)
        self.tree.add_command(leave)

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


@app_commands.command(description="Plays a song from YouTube, or adds it to the queue")
@app_commands.describe(query="A YouTube link, or words to search for")
@app_commands.guild_only()
async def play(interaction: discord.Interaction, query: str) -> None:
    member = interaction.user
    if (
        not isinstance(member, discord.Member)
        or not member.voice
        or not member.voice.channel
    ):
        await interaction.response.send_message(
            "Join a voice channel first.", ephemeral=True
        )
        return
    channel = member.voice.channel

    player = member.guild.voice_client
    if isinstance(player, Player) and player.channel != channel:
        await interaction.response.send_message(
            f"I'm in {player.channel.mention}. Join me there to add songs.",
            ephemeral=True,
        )
        return

    # Discord wants a response within 3 seconds, and this can take longer
    await interaction.response.defer()

    try:
        # Searching blocks, so run it in a thread to keep the bot responsive
        song = await asyncio.to_thread(find_song, query)
    except YouTubeError as error:
        logger.warning("Couldn't find a song for %r: %s", query, error)
        await _fail(interaction, str(error))
        return

    try:
        player = await _join(channel)
    except TimeoutError, discord.DiscordException:
        logger.exception("Couldn't join the voice channel")
        await _fail(interaction, "I couldn't join your voice channel.")
        return

    if isinstance(interaction.channel, discord.abc.Messageable):
        player.text_channel = interaction.channel
    action = "Playing" if player.add(song) else "Added to queue"
    await interaction.followup.send(f"{action}: {song.title}\n{song.url}")


@app_commands.command(description="Stops playing, clears the queue and leaves")
@app_commands.guild_only()
async def leave(interaction: discord.Interaction) -> None:
    voice = interaction.guild.voice_client if interaction.guild else None
    if not voice:
        await interaction.response.send_message(
            "I'm not in a voice channel.", ephemeral=True
        )
        return

    # Discord shows an error if we never respond, so respond privately and then clean up
    await interaction.response.defer(ephemeral=True)
    await voice.disconnect(force=False)
    await interaction.delete_original_response()


# One per server, so that two people using /play at once don't both make the bot join
_join_locks: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)


async def _join(channel: discord.VoiceChannel | discord.StageChannel) -> Player:
    """Joins a voice channel, or returns the player if we're already in this server."""
    async with _join_locks[channel.guild.id]:
        player = channel.guild.voice_client
        if isinstance(player, Player):
            return player
        return await channel.connect(cls=Player, timeout=15, self_deaf=True)


async def _fail(interaction: discord.Interaction, message: str) -> None:
    """Replaces the public "thinking" message with an error only the user can see."""
    await interaction.delete_original_response()
    await interaction.followup.send(message, ephemeral=True)
