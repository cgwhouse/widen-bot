import asyncio
import logging
import shlex
import time

import discord
from discord import app_commands

from widenbot.youtube import Track, YouTubeError, find_track

logger = logging.getLogger(__name__)

# Two Friends - Big Bootie Mix, Vol. 11
TEST_TRACK_URL = "https://www.youtube.com/watch?v=zK6oOJ1wz8k"

VOLUME = 0.25


class WidenBot(discord.Client):
    def __init__(self) -> None:
        super().__init__(intents=discord.Intents.default())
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


@app_commands.command(description="Plays a test track in your voice channel")
@app_commands.guild_only()
async def play(interaction: discord.Interaction) -> None:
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

    if member.guild.voice_client:
        await interaction.response.send_message(
            "I'm already in a voice channel. Use /leave first.", ephemeral=True
        )
        return

    # Discord wants a response within 3 seconds, and this will take longer
    await interaction.response.defer()

    try:
        voice = await member.voice.channel.connect(timeout=15, self_deaf=True)
    except TimeoutError, discord.ClientException:
        logger.exception("Couldn't join the voice channel")
        await interaction.followup.send("I couldn't join your voice channel.")
        return

    try:
        # yt-dlp blocks, so run it in a thread to keep the bot responsive
        track = await asyncio.to_thread(find_track, TEST_TRACK_URL)
        await asyncio.sleep(max(0, track.available_at - time.time()))

        # Someone may have used /leave while we were waiting
        if not voice.is_connected():
            await interaction.followup.send("Stopped before the track started.")
            return

        _start_playing(voice, track)
    except YouTubeError, discord.ClientException:
        logger.exception("Couldn't play %s", TEST_TRACK_URL)
        await _disconnect(voice)
        await interaction.followup.send("I couldn't play that track.")
        return

    await interaction.followup.send(f"Playing: {track.title}")


@app_commands.command(description="Stops playing and leaves the voice channel")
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


def _start_playing(voice: discord.VoiceClient, track: Track) -> None:
    loop = asyncio.get_running_loop()

    def on_finished(error: Exception | None) -> None:
        # discord.py calls this from its audio thread, so hand over to the bot's event loop
        if error:
            logger.error("Playback of %s failed: %s", track.title, error)
        else:
            logger.info("Finished playing %s", track.title)
        asyncio.run_coroutine_threadsafe(_disconnect(voice), loop)

    voice.play(_create_audio(track), after=on_finished)
    logger.info("Playing %s", track.title)


def _create_audio(track: Track) -> discord.FFmpegOpusAudio:
    """Starts ffmpeg, which downloads the stream, sets the volume and encodes for Discord."""
    headers = "".join(
        f"{name}: {value}\r\n" for name, value in track.http_headers.items()
    )
    return discord.FFmpegOpusAudio(
        track.stream_url,
        # Long streams get dropped now and then, so let ffmpeg reconnect
        before_options=(
            f"-headers {shlex.quote(headers)}"
            " -reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5"
        ),
        # By default ffmpeg hands over audio in 1 second blocks, which stutters at the start.
        # 20000 microseconds is one Discord packet.
        options=f"-vn -filter:a volume={VOLUME} -page_duration 20000",
    )


async def _disconnect(voice: discord.VoiceClient) -> None:
    if voice.is_connected():
        await voice.disconnect()
