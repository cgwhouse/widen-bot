import asyncio
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import discord
import pytest

from widenbot import player as player_module
from widenbot.player import Player
from widenbot.song_queue import Song
from widenbot.youtube import Stream, YouTubeError

UMBRELLA = Song("Umbrella", "umbrella-url")
DIG_IT = Song("Dig It", "dig-it-url")
BROKEN = Song("Broken", "broken-url")

HUMAN = SimpleNamespace(bot=False)
BOT = SimpleNamespace(bot=True)


class FakeTextChannel:
    def __init__(self):
        self.messages: list[str] = []

    async def send(self, content):
        self.messages.append(content)


class FakePlayer(Player):
    """A player with its connection to Discord replaced."""

    channel: Any
    text_channel: Any

    def __init__(self):
        super().__init__(MagicMock(), MagicMock())
        self.channel = SimpleNamespace(members=[BOT, HUMAN])
        self.text_channel = FakeTextChannel()
        self.played: list[Any] = []
        self.connected = True
        self._on_finished: Any = None

    def play(self, source, *, after=None, **options):
        self.played.append(source)
        self._on_finished = after

    def finish_song(self, error=None):
        on_finished, self._on_finished = self._on_finished, None
        on_finished(error)


@pytest.fixture
def lookups(monkeypatch):
    """Replaces everything outside the player, and lists the streams it looked for."""
    lookups = []

    def find_stream(url):
        lookups.append(url)
        if url == BROKEN.url:
            raise YouTubeError("No luck.")
        return Stream(url=url, http_headers={}, client="test")

    async def run_now(function, *args):
        return function(*args)

    async def disconnect(self, *, force=False):
        # Like the real one, this ends the current song before the connection closes
        if self._on_finished:
            self.finish_song()
        await settle()
        self.connected = False
        self.cleanup()

    # Without real threads, the tests always run in the same order
    monkeypatch.setattr(asyncio, "to_thread", run_now)
    monkeypatch.setattr(player_module, "find_stream", find_stream)
    monkeypatch.setattr(player_module, "create_audio", lambda stream: stream.url)
    monkeypatch.setattr(discord.VoiceClient, "__init__", lambda *args: None)
    monkeypatch.setattr(discord.VoiceClient, "disconnect", disconnect)
    monkeypatch.setattr(discord.VoiceClient, "cleanup", lambda self: None)
    return lookups


async def settle():
    """Lets the player do everything it can before the test continues."""
    for _ in range(20):
        await asyncio.sleep(0)


async def test_first_song_plays_now_and_the_rest_wait(lookups):
    player = FakePlayer()

    assert player.add(UMBRELLA) is True
    assert player.add(DIG_IT) is False
    await settle()

    assert player.played == [UMBRELLA.url]


async def test_next_song_plays_when_one_finishes(lookups):
    player = FakePlayer()
    player.add(UMBRELLA)
    player.add(DIG_IT)
    await settle()

    player.finish_song()
    await settle()

    assert player.played == [UMBRELLA.url, DIG_IT.url]


async def test_next_stream_is_found_early_and_only_once(lookups):
    player = FakePlayer()
    player.add(UMBRELLA)
    await settle()
    player.add(DIG_IT)
    await settle()
    assert lookups == [UMBRELLA.url, DIG_IT.url]

    player.finish_song()
    await settle()

    assert lookups == [UMBRELLA.url, DIG_IT.url]


async def test_stays_and_can_play_again_after_the_queue_runs_out(lookups):
    player = FakePlayer()
    player.add(UMBRELLA)
    await settle()
    player.finish_song()
    await settle()
    assert player.connected

    assert player.add(DIG_IT) is True
    await settle()

    assert player.played == [UMBRELLA.url, DIG_IT.url]


async def test_song_that_youtube_refuses_is_reported_and_skipped(lookups):
    player = FakePlayer()
    player.add(BROKEN)
    player.add(DIG_IT)
    await settle()

    assert player.played == [DIG_IT.url]
    assert player.text_channel.messages == ["Skipping Broken: No luck."]


async def test_song_that_fails_while_playing_is_reported_and_skipped(lookups):
    player = FakePlayer()
    player.add(UMBRELLA)
    player.add(DIG_IT)
    await settle()

    player.finish_song(RuntimeError("ffmpeg crashed"))
    await settle()

    assert player.played == [UMBRELLA.url, DIG_IT.url]
    assert player.text_channel.messages == [
        "Something went wrong while playing Umbrella."
    ]


async def test_leaving_does_not_start_the_next_song(lookups):
    player = FakePlayer()
    player.add(UMBRELLA)
    player.add(DIG_IT)
    await settle()

    await player.disconnect()
    await settle()

    assert player.played == [UMBRELLA.url]
    assert player.text_channel.messages == []


@pytest.fixture
def short_timeout(monkeypatch):
    monkeypatch.setattr(player_module, "ALONE_TIMEOUT", 0.04)
    monkeypatch.setattr(player_module, "ALONE_CHECK_INTERVAL", 0.01)


async def test_leaves_when_only_bots_are_left(lookups, short_timeout):
    player = FakePlayer()
    player.add(UMBRELLA)
    player.channel.members = [BOT, BOT]

    await asyncio.sleep(0.2)

    assert not player.connected


async def test_stays_while_someone_is_listening(lookups, short_timeout):
    player = FakePlayer()

    await asyncio.sleep(0.2)

    assert player.connected


async def test_stays_if_someone_comes_back_in_time(lookups, short_timeout):
    player = FakePlayer()
    player.channel.members = [BOT]
    await asyncio.sleep(0.02)
    player.channel.members = [BOT, HUMAN]

    await asyncio.sleep(0.2)

    assert player.connected
