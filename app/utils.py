"""Utility functions for formatting, URL validation, FFmpeg discovery, and OS actions."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional
from urllib.parse import parse_qs, urlparse

YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
    "www.youtu.be",
}

INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def is_valid_youtube_url(url: str) -> bool:
    """Return True if the URL looks like a valid YouTube video or playlist link."""
    if not url or not isinstance(url, str):
        return False
    url = url.strip()
    if not url.startswith(("http://", "https://")):
        return False
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    host = (parsed.hostname or "").lower()
    if host not in YOUTUBE_HOSTS:
        return False
    if host in {"youtu.be", "www.youtu.be"}:
        return bool(parsed.path.strip("/"))
    path = parsed.path.lower()
    query = parse_qs(parsed.query)
    if path.startswith("/watch") and ("v" in query or "list" in query):
        return True
    if path.startswith("/playlist") and "list" in query:
        return True
    if path.startswith(("/shorts/", "/live/", "/embed/")):
        return bool(path.strip("/").split("/")[-1])
    if path.startswith("/@") or path.startswith("/channel/") or path.startswith("/c/"):
        return True
    return False


def is_playlist_url(url: str) -> bool:
    """Return True if the URL explicitly points to a YouTube playlist."""
    if not is_valid_youtube_url(url):
        return False
    parsed = urlparse(url.strip())
    query = parse_qs(parsed.query)
    if parsed.path.lower().startswith("/playlist") and "list" in query:
        return True
    if "list" in query and not query.get("v"):
        return True
    return False


def has_playlist_param(url: str) -> bool:
    """Return True if the URL contains a `list=` query parameter (even alongside `v=`)."""
    if not is_valid_youtube_url(url):
        return False
    parsed = urlparse(url.strip())
    query = parse_qs(parsed.query)
    return bool(query.get("list"))


def format_bytes(num_bytes: Optional[float]) -> str:
    """Format byte count into a human-readable string."""
    if num_bytes is None or num_bytes < 0:
        return "—"
    units = ["Б", "КБ", "МБ", "ГБ", "ТБ"]
    value = float(num_bytes)
    for unit in units:
        if value < 1024.0 or unit == units[-1]:
            if unit == "Б":
                return f"{int(value)} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{value:.1f} ТБ"


def format_speed(bytes_per_sec: Optional[float]) -> str:
    """Format download speed in bytes/sec."""
    if bytes_per_sec is None or bytes_per_sec <= 0:
        return "—"
    return f"{format_bytes(bytes_per_sec)}/с"


def format_duration(seconds: Optional[float]) -> str:
    """Format duration in seconds as HH:MM:SS or MM:SS."""
    if seconds is None or seconds < 0:
        return "—"
    total = int(round(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def format_eta(seconds: Optional[float]) -> str:
    """Format ETA in seconds."""
    if seconds is None or seconds < 0:
        return "—"
    return format_duration(seconds)


def sanitize_filename(name: str, max_length: int = 120) -> str:
    """Remove Windows-illegal filename characters and trim whitespace."""
    cleaned = INVALID_FILENAME_CHARS.sub("_", name).strip(" .")
    if not cleaned:
        return "untitled"
    return cleaned[:max_length].rstrip(" .")


def find_ffmpeg(custom_path: Optional[str] = None) -> Optional[str]:
    """Locate an ffmpeg executable.

    Search order:
    1. User-configured custom_path (file or directory containing ffmpeg).
    2. Bundled next to the executable / repository (`ffmpeg.exe` or `ffmpeg/bin/ffmpeg.exe`).
    3. System PATH (`shutil.which("ffmpeg")`).
    4. `imageio-ffmpeg` bundled binary if installed.
    """
    if custom_path:
        p = Path(custom_path).expanduser()
        if p.is_file() and os.access(p, os.X_OK):
            return str(p)
        if p.is_dir():
            for candidate_name in ("ffmpeg.exe", "ffmpeg"):
                candidate = p / candidate_name
                if candidate.is_file():
                    return str(candidate)

    # Check PyInstaller _MEIPASS bundle first (for portable --onefile .exe)
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        meipass_dir = Path(meipass)
        for candidate_name in ("ffmpeg.exe", "ffmpeg"):
            candidate = meipass_dir / candidate_name
            if candidate.is_file():
                return str(candidate)

    # Check next to frozen executable or project root
    if getattr(sys, "frozen", False):
        base_dir = Path(sys.executable).resolve().parent
    else:
        base_dir = Path(__file__).resolve().parent.parent

    local_candidates = [
        base_dir / "ffmpeg.exe",
        base_dir / "ffmpeg" / "bin" / "ffmpeg.exe",
        base_dir / "ffmpeg" / "ffmpeg.exe",
        base_dir / "ffmpeg",
    ]
    for candidate in local_candidates:
        if candidate.is_file():
            return str(candidate)

    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg

    try:
        import imageio_ffmpeg  # type: ignore

        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).is_file():
            return exe
    except Exception:
        pass

    return None


def get_default_download_dir() -> str:
    """Return the default Downloads/YouTube directory path."""
    downloads = Path.home() / "Downloads" / "YouTube"
    return str(downloads)


def open_path_in_explorer(path: str) -> None:
    """Open a folder or highlight a file in the OS file manager."""
    target = Path(path)
    if not target.exists():
        target = target.parent
    if not target.exists():
        return

    if sys.platform.startswith("win"):
        if target.is_file():
            subprocess.Popen(["explorer", "/select,", str(target)])
        else:
            os.startfile(str(target))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        if target.is_file():
            subprocess.Popen(["open", "-R", str(target)])
        else:
            subprocess.Popen(["open", str(target)])
    else:
        folder = target if target.is_dir() else target.parent
        subprocess.Popen(["xdg-open", str(folder)])
