from widenbot.song_queue import Song, SongQueue

UMBRELLA = Song("Umbrella", "https://www.youtube.com/watch?v=umbrella")
DIG_IT = Song("Dig It", "https://www.youtube.com/watch?v=dig-it")


def test_new_queue_is_empty():
    queue = SongQueue()

    assert queue.current is None
    assert queue.upcoming == ()


def test_added_song_waits_until_the_queue_advances():
    queue = SongQueue()

    queue.add(UMBRELLA)

    assert queue.current is None
    assert queue.upcoming == (UMBRELLA,)


def test_songs_play_in_the_order_they_were_added():
    queue = SongQueue()
    queue.add(UMBRELLA)
    queue.add(DIG_IT)

    assert queue.advance() == UMBRELLA
    assert queue.current == UMBRELLA
    assert queue.upcoming == (DIG_IT,)

    assert queue.advance() == DIG_IT
    assert queue.current == DIG_IT
    assert queue.upcoming == ()


def test_nothing_is_playing_after_the_last_song():
    queue = SongQueue()
    queue.add(UMBRELLA)
    queue.advance()

    assert queue.advance() is None
    assert queue.current is None


def test_queue_can_be_used_again_after_running_out():
    queue = SongQueue()
    queue.advance()

    queue.add(DIG_IT)

    assert queue.advance() == DIG_IT


def test_the_same_song_can_be_queued_twice():
    queue = SongQueue()
    queue.add(UMBRELLA)
    queue.add(UMBRELLA)

    assert queue.advance() == UMBRELLA
    assert queue.advance() == UMBRELLA


def test_each_queue_has_its_own_songs():
    first, second = SongQueue(), SongQueue()

    first.add(UMBRELLA)

    assert second.upcoming == ()
