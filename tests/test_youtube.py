import pytest

from widenbot.youtube import YouTubeError, _find_video

VIDEO = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


@pytest.mark.parametrize(
    "link",
    [
        VIDEO,
        "https://youtu.be/dQw4w9WgXcQ?si=abc",
        "https://m.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://music.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://www.youtube.com/shorts/dQw4w9WgXcQ",
        f"<{VIDEO}>",
        f"  {VIDEO}  ",
        # From inside a playlist: only the video itself
        f"{VIDEO}&list=PL123&index=2",
        "https://www.youtube.com/watch?list=PL123&v=dQw4w9WgXcQ",
    ],
)
def test_links_are_reduced_to_one_video(link):
    assert _find_video(link) == VIDEO


@pytest.mark.parametrize(
    "link",
    [
        "http://192.168.1.1/admin",
        "https://example.com/watch?v=dQw4w9WgXcQ",
        "https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC",
        "https://www.youtube.com/playlist?list=PL123",
        "https://www.youtube.com/@TwoFriends",
    ],
)
def test_other_links_are_refused(link):
    with pytest.raises(YouTubeError, match="only play links to YouTube videos"):
        _find_video(link)


@pytest.mark.parametrize("query", ["", "   ", "<>"])
def test_blank_queries_are_refused(query):
    with pytest.raises(YouTubeError, match="Tell me what to play"):
        _find_video(query)
