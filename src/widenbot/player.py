"""Plays one server's queue in a voice channel."""

import asyncio
import logging
import shlex

import discord

from widenbot.song_queue import Song, SongQueue
from widenbot.youtube import Stream, YouTubeError, find_stream

logger = logging.getLogger(__name__)

VOLUME = 0.25

# How long to stay in a voice channel with nobody else in it, and how often to look
ALONE_TIMEOUT = 30
ALONE_CHECK_INTERVAL = 5


class Player(discord.VoiceClient):
    """A voice connection that works through a queue of songs.

    discord.py creates this when the bot joins a channel, and it lasts until the bot leaves.
    """

    def __init__(
        self, client: discord.Client, channel: discord.abc.Connectable
    ) -> None:
        super().__init__(client, channel)
        self.songs = SongQueue()
        # Where to report songs that won't play
        self.text_channel: discord.abc.Messageable | None = None
        self._song_added = asyncio.Event()
        # The stream we're finding early, and the song it's for
        self._next_stream: tuple[Song, asyncio.Task[Stream]] | None = None
        self._play_task = asyncio.create_task(self._play_songs())
        self._alone_task = asyncio.create_task(self._leave_when_alone())

    def add(self, song: Song) -> bool:
        """Adds a song to the queue. Returns True if it's next and nothing is playing."""
        plays_now = self.songs.current is None and not self.songs.upcoming
        self.songs.add(song)
        self._song_added.set()
        if self.songs.current:
            self._find_next_stream()
        return plays_now

    async def disconnect(self, *, force: bool = False) -> None:
        # Otherwise, stopping the current song would start the next one
        self._play_task.cancel()
        await super().disconnect(force=force)

    def cleanup(self) -> None:
        """Called by discord.py when the connection has ended, whatever the reason."""
        super().cleanup()
        self._play_task.cancel()
        self._alone_task.cancel()

    async def _play_songs(self) -> None:
        while True:
            song = self.songs.advance()
            if not song:
                self._song_added.clear()
                await self._song_added.wait()
                continue

            try:
                stream = await self._find_stream(song)
                self._find_next_stream()
                logger.info("Playing %s", song.title)
                await self._play_to_end(stream)
            except YouTubeError as error:
                await self._report(f"Skipping {song.title}: {error}")
            except Exception:
                # One bad song shouldn't stop the rest of the queue
                logger.exception("Couldn't play %s", song.url)
                await self._report(f"Something went wrong while playing {song.title}.")

    def _find_stream(self, song: Song) -> asyncio.Task[Stream]:
        """Starts finding a song's stream, unless we already have."""
        if not self._next_stream or self._next_stream[0] is not song:
            # yt-dlp blocks, so run it in a thread to keep the bot responsive
            task = asyncio.create_task(asyncio.to_thread(find_stream, song.url))
            self._next_stream = (song, task)
        return self._next_stream[1]

    def _find_next_stream(self) -> None:
        """Finds the next song's stream early, to keep the gap between songs short."""
        if self.songs.upcoming:
            self._find_stream(self.songs.upcoming[0])

    async def _play_to_end(self, stream: Stream) -> None:
        loop = asyncio.get_running_loop()
        finished: asyncio.Queue[Exception | None] = asyncio.Queue()

        def on_finished(error: Exception | None) -> None:
            # discord.py calls this from its audio thread, so hand over to the event loop
            loop.call_soon_threadsafe(finished.put_nowait, error)

        self.play(create_audio(stream), after=on_finished)
        if error := await finished.get():
            raise error

    async def _leave_when_alone(self) -> None:
        alone_for = 0
        while alone_for < ALONE_TIMEOUT:
            await asyncio.sleep(ALONE_CHECK_INTERVAL)
            has_listeners = any(not member.bot for member in self.channel.members)
            alone_for = 0 if has_listeners else alone_for + ALONE_CHECK_INTERVAL

        logger.info("Leaving %s, everyone else has left", self.channel)
        await self.disconnect()

    async def _report(self, message: str) -> None:
        if not self.text_channel:
            return
        try:
            await self.text_channel.send(message)
        except discord.HTTPException:
            logger.warning("Couldn't send a message: %s", message, exc_info=True)


def create_audio(stream: Stream) -> discord.AudioSource:
    """Starts ffmpeg, which downloads the stream, sets the volume and encodes for Discord."""
    headers = "".join(
        f"{name}: {value}\r\n" for name, value in stream.http_headers.items()
    )
    return discord.FFmpegOpusAudio(
        stream.url,
        # Long streams get dropped now and then, so let ffmpeg reconnect
        before_options=(
            f"-headers {shlex.quote(headers)}"
            " -reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5"
        ),
        # By default ffmpeg hands over audio in 1 second blocks, which stutters at the start.
        # 20000 microseconds is one Discord packet.
        options=f"-vn -filter:a volume={VOLUME} -page_duration 20000",
    )
