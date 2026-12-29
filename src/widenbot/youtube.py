"""Turns YouTube links into audio streams.

Run this file directly to test YouTube access without Discord:

    uv run python -m widenbot.youtube <url>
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

logger = logging.getLogger(__name__)

# The YouTube apps that yt-dlp can imitate, in the order we try them.
# - web_music needs a PO token, but its streams start immediately.
# - default is yt-dlp's own choice. It works without a token, but YouTube refuses the
#   stream for the first few seconds, while a real viewer would be watching an ad.
CLIENTS = ("web_music", "default")

# yt-dlp reports an ad wait for these too, but their streams work without it
NO_WAIT_CLIENTS = ("web_music",)

DEFAULT_POT_PROVIDER_URL = "http://127.0.0.1:4416"


class YouTubeError(Exception):
    """YouTube wouldn't give us a playable stream."""


@dataclass(frozen=True)
class Track:
    title: str
    stream_url: str
    # Must be sent with every request for stream_url
    http_headers: dict[str, str]
    # Unix time from which YouTube will serve the stream, or 0 for immediately
    available_at: float
    size_bytes: int | None
    client: str


def find_track(url: str, clients: tuple[str, ...] = CLIENTS) -> Track:
    """Looks up a video. Takes a few seconds and blocks, so don't call it from async code."""
    for client in clients:
        try:
            with yt_dlp.YoutubeDL(_options(client)) as ydl:
                info: dict[str, Any] = ydl.extract_info(url, download=False)
        except yt_dlp.utils.DownloadError:
            # yt-dlp has already logged the reason
            logger.warning("YouTube client %s couldn't load %s", client, url)
            continue

        return Track(
            title=info["title"],
            stream_url=info["url"],
            http_headers=info["http_headers"],
            available_at=(
                0 if client in NO_WAIT_CLIENTS else info.get("available_at") or 0
            ),
            size_bytes=info.get("filesize"),
            client=client,
        )

    raise YouTubeError(f"No YouTube client could load {url}")


def _options(client: str) -> dict[str, Any]:
    options: dict[str, Any] = {
        # Audio only. If a client has none, we want the next client, not a video stream
        "format": "bestaudio[acodec=opus]/bestaudio",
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


def _check(url: str, clients: tuple[str, ...]) -> None:
    started = time.monotonic()
    track = find_track(url, clients)
    print(f"Found:  {track.title}")
    print(f"Client: {track.client} ({time.monotonic() - started:.1f}s lookup)")

    try:
        _fetch(track, 0)
        print("Start:  OK immediately")
    except urllib.error.HTTPError:
        wait = track.available_at - time.time()
        if wait <= 0:
            raise
        time.sleep(wait + 1)
        _fetch(track, 0)
        print(f"Start:  OK after waiting {wait + 1:.1f}s")

    # Some clients serve the start of a track and then refuse the rest
    if track.size_bytes:
        _fetch(track, max(track.size_bytes - 65536, 0))
        print("End:    OK")
    else:
        print("End:    not checked, YouTube didn't give a size")


def main() -> None:
    parser = argparse.ArgumentParser(description="Test YouTube access without Discord.")
    parser.add_argument("url")
    parser.add_argument("--client", help="only try this YouTube client")
    parser.add_argument(
        "-v", "--verbose", action="store_true", help="show yt-dlp's output"
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING)
    try:
        _check(args.url, (args.client,) if args.client else CLIENTS)
    except (YouTubeError, OSError) as error:
        sys.exit(f"FAILED: {error}")


if __name__ == "__main__":
    main()
