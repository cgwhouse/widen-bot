"""Keeps track of what's playing and what comes next. Knows nothing about Discord."""

from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class Song:
    title: str
    url: str


class SongQueue:
    """The songs for one Discord server."""

    def __init__(self) -> None:
        self._current: Song | None = None
        self._upcoming: deque[Song] = deque()

    @property
    def current(self) -> Song | None:
        """The song that's playing, or None if nothing is."""
        return self._current

    @property
    def upcoming(self) -> tuple[Song, ...]:
        """The songs that are waiting, with the next one first."""
        return tuple(self._upcoming)

    def add(self, song: Song) -> None:
        """Adds a song to the end. It waits there until advance() reaches it."""
        self._upcoming.append(song)

    def advance(self) -> Song | None:
        """Moves on to the next song and returns it, or None if there isn't one."""
        self._current = self._upcoming.popleft() if self._upcoming else None
        return self._current
