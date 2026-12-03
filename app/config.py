"""Persistent application settings."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

from app.utils import get_default_download_dir


def get_config_dir() -> Path:
    """Return the platform-appropriate configuration directory."""
    if sys.platform.startswith("win"):
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / "YTDownloader"
    return Path.home() / ".config" / "yt_downloader"


@dataclass
class AppSettings:
    """User-configurable settings persisted as JSON."""

    download_dir: str = ""
    default_mode: str = "video"  # "video" or "audio"
    video_quality: str = "1080p"  # "best", "2160p", "1440p", "1080p", "720p", "480p", "360p"
    audio_bitrate: str = "320"  # "320", "256", "192", "128"
    theme: str = "dark"  # "dark", "light", "system"
    playlist_subfolder: bool = True
    embed_thumbnail: bool = True
    ffmpeg_path: str = ""
    cookies_from_browser: str = ""  # "", "chrome", "edge", "firefox", "brave", "opera"
    proxy: str = ""  # e.g. "http://127.0.0.1:10809" or "socks5://127.0.0.1:10808"
    force_ipv4: bool = True

    def __post_init__(self) -> None:
        if not self.download_dir:
            self.download_dir = get_default_download_dir()


class SettingsManager:
    """Load and save AppSettings to disk."""

    def __init__(self, config_path: Optional[Path] = None) -> None:
        self.config_path = config_path or (get_config_dir() / "settings.json")
        self.settings = self.load()

    def load(self) -> AppSettings:
        if self.config_path.is_file():
            try:
                raw = json.loads(self.config_path.read_text(encoding="utf-8"))
                valid_fields = {f for f in AppSettings.__dataclass_fields__}
                filtered = {k: v for k, v in raw.items() if k in valid_fields}
                return AppSettings(**filtered)
            except (OSError, json.JSONDecodeError, TypeError):
                return AppSettings()
        return AppSettings()

    def save(self, settings: Optional[AppSettings] = None) -> None:
        if settings is not None:
            self.settings = settings
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text(
            json.dumps(asdict(self.settings), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
