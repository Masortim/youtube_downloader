"""Unit tests for app.downloader."""

import threading
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app.downloader import (
    DownloadCancelledError,
    DownloadOptions,
    ProgressUpdate,
    build_format_selector,
    download_media,
    fetch_media_info,
    format_playlist_items,
)


def test_build_format_selector() -> None:
    assert build_format_selector("audio", "1080p", True) == "bestaudio/best"
    assert "height<=1080" in build_format_selector("video", "1080p", True)
    assert "bestvideo" in build_format_selector("video", "best", True)
    assert "bestvideo" not in build_format_selector("video", "720p", False)


def test_format_playlist_items() -> None:
    assert format_playlist_items([1, 2, 3, 5, 7, 8, 9]) == "1-3,5,7-9"
    assert format_playlist_items([4, 2, 2, 1]) == "1-2,4"
    assert format_playlist_items([]) == ""


def test_fetch_media_info_playlist() -> None:
    fake_info = {
        "_type": "playlist",
        "title": "My Playlist",
        "uploader": "Channel",
        "entries": [
            {"id": "v1", "title": "First", "duration": 120},
            {"id": "v2", "title": "Second", "duration": 240},
        ],
    }
    mock_ydl = MagicMock()
    mock_ydl.__enter__.return_value.extract_info.return_value = fake_info

    with patch("app.downloader.yt_dlp.YoutubeDL", return_value=mock_ydl):
        info = fetch_media_info("https://www.youtube.com/playlist?list=PL123")

    assert info.is_playlist is True
    assert info.title == "My Playlist"
    assert len(info.entries) == 2
    assert info.entries[0].url == "https://www.youtube.com/watch?v=v1"


def test_download_media_cancellation(tmp_path: Path) -> None:
    cancel_event = threading.Event()
    cancel_event.set()
    updates: list[ProgressUpdate] = []

    mock_ydl = MagicMock()
    opts = DownloadOptions(
        url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        mode="video",
        output_dir=str(tmp_path),
    )

    with patch("app.downloader.yt_dlp.YoutubeDL", return_value=mock_ydl):
        with pytest.raises(DownloadCancelledError):
            download_media(opts, updates.append, cancel_event)

    assert updates[-1].status == "cancelled"
