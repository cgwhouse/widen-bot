import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from widenbot import bot
from widenbot.player import Player
from widenbot.song_queue import Song

UMBRELLA = Song("Umbrella", "umbrella-url")


@pytest.fixture(autouse=True)
def no_youtube(monkeypatch):
    monkeypatch.setattr(bot, "find_song", lambda query: UMBRELLA)


def make_player(channel, plays_now=True):
    player = MagicMock(spec=Player)
    player.channel = channel
    player.add.return_value = plays_now
    return player


def make_channel(guild):
    """A voice channel that takes a moment to join, like a real one."""
    channel = MagicMock(spec=discord.VoiceChannel, guild=guild, mention="#music")

    async def connect(**options):
        await asyncio.sleep(0.01)
        guild.voice_client = make_player(channel)
        return guild.voice_client

    channel.connect = AsyncMock(side_effect=connect)
    return channel


def make_interaction(guild, channel):
    """Someone in a voice channel using a command."""
    member = MagicMock(spec=discord.Member, guild=guild)
    member.voice = SimpleNamespace(channel=channel) if channel else None
    interaction = AsyncMock()
    interaction.user = member
    return interaction


def make_guild():
    return SimpleNamespace(id=1, voice_client=None)


async def play(interaction):
    await bot.play.callback(interaction, "umbrella")  # ty: ignore


async def test_play_needs_a_voice_channel():
    interaction = make_interaction(make_guild(), None)

    await play(interaction)

    interaction.response.send_message.assert_awaited_once_with(
        "Join a voice channel first.", ephemeral=True
    )


async def test_play_joins_and_plays():
    guild = make_guild()
    interaction = make_interaction(guild, make_channel(guild))

    await play(interaction)

    guild.voice_client.add.assert_called_once_with(UMBRELLA)
    interaction.followup.send.assert_awaited_once_with(
        "Playing: Umbrella\numbrella-url"
    )


async def test_play_adds_to_the_queue_while_playing():
    guild = make_guild()
    channel = make_channel(guild)
    guild.voice_client = make_player(channel, plays_now=False)
    interaction = make_interaction(guild, channel)

    await play(interaction)

    channel.connect.assert_not_awaited()
    interaction.followup.send.assert_awaited_once_with(
        "Added to queue: Umbrella\numbrella-url"
    )


async def test_play_does_not_follow_people_to_other_channels():
    guild = make_guild()
    guild.voice_client = make_player(make_channel(guild))
    elsewhere = make_channel(guild)
    interaction = make_interaction(guild, elsewhere)

    await play(interaction)

    elsewhere.connect.assert_not_awaited()
    guild.voice_client.add.assert_not_called()
    interaction.response.send_message.assert_awaited_once_with(
        "I'm in #music. Join me there to add songs.", ephemeral=True
    )


async def test_two_people_using_play_at_once_share_one_player():
    guild = make_guild()
    channel = make_channel(guild)

    await asyncio.gather(
        play(make_interaction(guild, channel)), play(make_interaction(guild, channel))
    )

    channel.connect.assert_awaited_once()
    assert guild.voice_client.add.call_count == 2
