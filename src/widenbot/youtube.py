"""Turns YouTube links and searches into audio streams.

Run this file directly to test YouTube access without Discord:

    uv run python -m widenbot.youtube <link or search words>
"""

import argparse
import logging
import os
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

import yt_dlp
from yt_dlp.extractor.youtube import YoutubeIE

logger = logging.getLogger(__name__)

# The YouTube apps that yt-dlp can imitate, in the order we try them. YouTube changes what
# each one can do without warning, so find_track checks every stream before using it.
# - visionos starts within a second or two, but its streams are refused about a third of the
#   time. That's random and quick to detect, so it's worth a second try.
# - default is yt-dlp's own choice. It's reliable, but makes us wait a few seconds.
# - mweb needs a PO token, and usually only has a small video with sound.
CLIENTS = ("visionos", "visionos", "default", "mweb")

DEFAULT_POT_PROVIDER_URL = "http://127.0.0.1:4416"


class YouTubeError(Exception):
    """We couldn't get a track. The message is written for the person who asked for it."""


@dataclass(frozen=True)
class Track:
    title: str
    url: str
    stream_url: str
    # Must be sent with every request for stream_url
    http_headers: dict[str, str]
    client: str


def find_track(query: str, clients: tuple[str, ...] = CLIENTS) -> Track:
    """Finds a stream for a link or search, and checks that YouTube will serve all of it.

    Takes up to 10 seconds or so and blocks, so don't call it from async code.
    """
    url = _find_video(query)
    for client in clients:
        try:
            with yt_dlp.YoutubeDL(_options(client)) as ydl:
                info: dict[str, Any] = ydl.extract_info(url, download=False)
        except yt_dlp.utils.DownloadError:
            # yt-dlp has already logged the reason
            logger.warning("YouTube client %s couldn't load %s", client, url)
            continue

        track = Track(
            title=info["title"],
            url=url,
            stream_url=info["url"],
            http_headers=info["http_headers"],
            client=client,
        )
        try:
            _verify(track, info.get("available_at") or 0, info.get("filesize"))
        except OSError as error:
            logger.warning(
                "YouTube client %s refused to stream %s: %s", client, url, error
            )
            continue

        return track

    logger.error("No YouTube client could play %s", url)
    raise YouTubeError("YouTube wouldn't let me play that video.")


def _find_video(query: str) -> str:
    """Returns the address of the video that a link or search refers to."""
    # People put links in <> to stop Discord from showing a preview
    query = query.strip().strip("<>").strip()
    if not query:
        raise YouTubeError(
            "Tell me what to play: a YouTube link, or words to search for."
        )

    # Only the video ID is kept from a link. Otherwise, anyone in the server could make the
    # bot open any address, including ones on its own network.
    if query.lower().startswith(("http://", "https://")):
        video_id = YoutubeIE.get_temp_id(query)
        if not video_id:
            raise YouTubeError("I can only play links to YouTube videos.")
        return f"https://www.youtube.com/watch?v={video_id}"

    options = {"extract_flat": True, "socket_timeout": 15, "logger": logger}
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            results = ydl.extract_info(f"ytsearch1:{query}", download=False)["entries"]
    except yt_dlp.utils.DownloadError as error:
        raise YouTubeError("YouTube's search isn't working right now.") from error

    if not results:
        raise YouTubeError("I couldn't find anything on YouTube for that.")
    return results[0]["url"]


def _verify(track: Track, available_at: float, size_bytes: int | None) -> None:
    """Raises OSError if YouTube refuses to serve the start or end of the stream."""
    # YouTube can refuse a stream for the first few seconds, while a viewer would see an ad.
    # It often opens earlier than promised, so keep trying until then.
    while True:
        try:
            _fetch(track, 0)
            break
        except urllib.error.HTTPError:
            if time.time() > available_at:
                raise
            time.sleep(0.5)

    # Without a valid PO token, some clients serve the first minute and refuse the rest
    if size_bytes:
        _fetch(track, max(size_bytes - 65536, 0))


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


def _fetch(track: Track, start: int, length: int = 65536) -> None:
    """Downloads a small piece of the stream, raising HTTPError if YouTube refuses."""
    byte_range = f"bytes={start}-{start + length - 1}"
    request = urllib.request.Request(
        track.stream_url, headers={**track.http_headers, "Range": byte_range}
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        response.read()


def _check(query: str, clients: tuple[str, ...]) -> None:
    started = time.monotonic()
    track = find_track(query, clients)
    print(f"Found:  {track.title} ({track.url})")
    print(f"Client: {track.client}")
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
