"""Finds songs on YouTube, and audio streams for them.

Run this file directly to test YouTube access without Discord:

    uv run python -m widenbot.youtube <link or search words>
"""

import argparse
import json
import logging
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

import yt_dlp
from yt_dlp.extractor.youtube import YoutubeIE

from widenbot.song_queue import Song

logger = logging.getLogger(__name__)

# The YouTube apps that yt-dlp can imitate, in the order we try them. YouTube changes what
# each one can do without warning, so find_stream checks every stream before using it.
# - visionos starts within a second or two, but its streams are refused about a third of the
#   time. That's random and quick to detect, so it's worth a second try.
# - default is yt-dlp's own choice. It's reliable, but makes us wait a few seconds.
# - mweb needs a PO token, and usually only has a small video with sound.
CLIENTS = ("visionos", "visionos", "default", "mweb")

DEFAULT_POT_PROVIDER_URL = "http://127.0.0.1:4416"


class YouTubeError(Exception):
    """Something went wrong. The message is written for the person who asked for the song."""


@dataclass(frozen=True)
class Stream:
    url: str
    # Must be sent with every request for the url
    http_headers: dict[str, str]
    client: str


def find_song(query: str) -> Song:
    """Finds the video that a link or search refers to. Blocks for about a second."""
    # People put links in <> to stop Discord from showing a preview
    query = query.strip().strip("<>").strip()
    if not query:
        raise YouTubeError(
            "Tell me what to play: a YouTube link, or words to search for."
        )

    if query.lower().startswith(("http://", "https://")):
        url = _clean_link(query)
        return Song(title=_find_title(url), url=url)

    options = {"extract_flat": True, "socket_timeout": 15, "logger": logger}
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            results = ydl.extract_info(f"ytsearch1:{query}", download=False)["entries"]
    except yt_dlp.utils.DownloadError as error:
        raise YouTubeError("YouTube's search isn't working right now.") from error

    if not results:
        raise YouTubeError("I couldn't find anything on YouTube for that.")
    return Song(title=results[0]["title"], url=results[0]["url"])


def _clean_link(link: str) -> str:
    """Keeps only the video ID from a link.

    Otherwise, anyone in the server could make the bot open any address, including ones on
    its own network.
    """
    video_id = YoutubeIE.get_temp_id(link)
    if not video_id:
        raise YouTubeError("I can only play links to YouTube videos.")
    return f"https://www.youtube.com/watch?v={video_id}"


def _find_title(url: str) -> str:
    query = urllib.parse.urlencode({"url": url, "format": "json"})
    try:
        with urllib.request.urlopen(
            f"https://www.youtube.com/oembed?{query}", timeout=10
        ) as response:
            return json.load(response)["title"]
    except urllib.error.HTTPError as error:
        if error.code in (400, 404):
            raise YouTubeError("I couldn't find that video.") from error
    except OSError:
        logger.warning("Couldn't look up the title of %s", url, exc_info=True)
    # Some videos don't share their title, but may still play
    return "Unknown title"


def find_stream(url: str, clients: tuple[str, ...] = CLIENTS) -> Stream:
    """Finds a video's audio stream, and checks that YouTube will serve all of it.

    Takes up to 10 seconds or so and blocks, so don't call it from async code. The stream
    stops working after about 6 hours.
    """
    for client in clients:
        try:
            with yt_dlp.YoutubeDL(_options(client)) as ydl:
                info: dict[str, Any] = ydl.extract_info(url, download=False)
        except yt_dlp.utils.DownloadError:
            # yt-dlp has already logged the reason
            logger.warning("YouTube client %s couldn't load %s", client, url)
            continue

        stream = Stream(
            url=info["url"], http_headers=info["http_headers"], client=client
        )
        try:
            _verify(stream, info.get("available_at") or 0, info.get("filesize"))
        except OSError as error:
            logger.warning(
                "YouTube client %s refused to stream %s: %s", client, url, error
            )
            continue

        return stream

    logger.error("No YouTube client could play %s", url)
    raise YouTubeError("YouTube wouldn't let me play that video.")


def _verify(stream: Stream, available_at: float, size_bytes: int | None) -> None:
    """Raises OSError if YouTube refuses to serve the start or end of the stream."""
    # YouTube can refuse a stream for the first few seconds, while a viewer would see an ad.
    # It often opens earlier than promised, so keep trying until then.
    while True:
        try:
            _fetch(stream, 0)
            break
        except urllib.error.HTTPError:
            if time.time() > available_at:
                raise
            time.sleep(0.5)

    # Without a valid PO token, some clients serve the first minute and refuse the rest
    if size_bytes:
        _fetch(stream, max(size_bytes - 65536, 0))


def _options(client: str) -> dict[str, Any]:
    options: dict[str, Any] = {
        # Format 18 is a small video with sound, for clients that have no audio-only streams
        "format": "bestaudio[acodec=opus]/bestaudio/18",
        "noplaylist": True,
        "socket_timeout": 15,
        "logger": logger,
        "extractor_args": {
            "youtube": {"player_client": [client]},
            "youtubepot-bgutilhttp": {
                "base_url": [
                    os.environ.get("POT_PROVIDER_URL") or DEFAULT_POT_PROVIDER_URL
                ]
            },
        },
    }
    if cookies_file := os.environ.get("YOUTUBE_COOKIES_FILE"):
        options["cookiefile"] = cookies_file
    return options


def _fetch(stream: Stream, start: int, length: int = 65536) -> None:
    """Downloads a small piece of the stream, raising HTTPError if YouTube refuses."""
    byte_range = f"bytes={start}-{start + length - 1}"
    request = urllib.request.Request(
        stream.url, headers={**stream.http_headers, "Range": byte_range}
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        response.read()


def _check(query: str, clients: tuple[str, ...]) -> None:
    started = time.monotonic()
    song = find_song(query)
    print(f"Found:  {song.title} ({song.url})")
    stream = find_stream(song.url, clients)
    print(f"Client: {stream.client}")
    print(f"Stream: OK, ready to play after {time.monotonic() - started:.1f}s")


def main() -> None:
    parser = argparse.ArgumentParser(description="Test YouTube access without Discord.")
    parser.add_argument("query", help="YouTube link, or search words in quotes")
    parser.add_argument("--client", help="only try this YouTube client")
    parser.add_argument(
        "-v", "--verbose", action="store_true", help="show yt-dlp's output"
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING)
    try:
        _check(args.query, (args.client,) if args.client else CLIENTS)
    except YouTubeError as error:
        sys.exit(f"FAILED: {error}")


if __name__ == "__main__":
    main()
