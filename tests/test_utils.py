"""Unit tests for app.utils."""

from app.utils import (
    find_ffmpeg,
    format_bytes,
    format_duration,
    format_speed,
    has_playlist_param,
    is_playlist_url,
    is_valid_youtube_url,
    sanitize_filename,
)


def test_is_valid_youtube_url() -> None:
    assert is_valid_youtube_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert is_valid_youtube_url("https://youtu.be/dQw4w9WgXcQ")
    assert is_valid_youtube_url("https://www.youtube.com/playlist?list=PL123456")
    assert is_valid_youtube_url("https://music.youtube.com/watch?v=abc123&list=PL99")
    assert is_valid_youtube_url("https://www.youtube.com/shorts/abcdefghijk")
    assert not is_valid_youtube_url("")
    assert not is_valid_youtube_url("not a url")
    assert not is_valid_youtube_url("https://example.com/watch?v=123")
    assert not is_valid_youtube_url("https://www.youtube.com/")


def test_playlist_detection() -> None:
    assert is_playlist_url("https://www.youtube.com/playlist?list=PL123")
    assert not is_playlist_url("https://www.youtube.com/watch?v=abc&list=PL123")
    assert has_playlist_param("https://www.youtube.com/watch?v=abc&list=PL123")
    assert not has_playlist_param("https://www.youtube.com/watch?v=abc")


def test_formatting_helpers() -> None:
    assert format_bytes(None) == "—"
    assert format_bytes(512) == "512 Б"
    assert format_bytes(1024 * 1024) == "1.0 МБ"
    assert format_speed(2 * 1024 * 1024) == "2.0 МБ/с"
    assert format_duration(65) == "1:05"
    assert format_duration(3661) == "1:01:01"
    assert format_duration(None) == "—"


def test_sanitize_filename() -> None:
    assert sanitize_filename('My: "Best" / Video? *2026*') == "My_ _Best_ _ Video_ _2026_"
    assert sanitize_filename("   ...  ") == "untitled"


def test_find_ffmpeg_with_imageio_fallback() -> None:
    # imageio-ffmpeg is installed in our venv, so find_ffmpeg should find it
    exe = find_ffmpeg()
    assert exe is not None
