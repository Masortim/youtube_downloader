"""Core YouTube inspection and download engine powered by yt-dlp."""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, List, Optional

import yt_dlp

from app.utils import find_ffmpeg, sanitize_filename

VIDEO_QUALITIES = [
    ("Лучшее", "best"),
    ("4K (2160p)", "2160p"),
    ("2K (1440p)", "1440p"),
    ("Full HD (1080p)", "1080p"),
    ("HD (720p)", "720p"),
    ("SD (480p)", "480p"),
    ("360p", "360p"),
]

AUDIO_BITRATES = [
    ("320 kbps (Лучшее)", "320"),
    ("256 kbps", "256"),
    ("192 kbps (Стандарт)", "192"),
    ("128 kbps (Компакт)", "128"),
]


class DownloadCancelledError(Exception):
    """Raised when the user cancels an active download."""


@dataclass
class VideoEntry:
    """Single item inside a playlist."""

    index: int
    video_id: str
    title: str
    url: str
    duration: Optional[float] = None
    uploader: str = ""
    thumbnail: str = ""


@dataclass
class MediaInfo:
    """Metadata returned when analyzing a YouTube URL."""

    url: str
    title: str
    uploader: str = ""
    duration: Optional[float] = None
    thumbnail: str = ""
    is_playlist: bool = False
    entries: List[VideoEntry] = field(default_factory=list)


@dataclass
class DownloadOptions:
    """Configuration for a single download job."""

    url: str
    mode: str  # "video" or "audio"
    output_dir: str
    video_quality: str = "1080p"
    audio_bitrate: str = "320"
    is_playlist: bool = False
    playlist_title: str = ""
    selected_indices: Optional[List[int]] = None
    playlist_subfolder: bool = True
    embed_thumbnail: bool = True
    ffmpeg_path: str = ""
    cookies_from_browser: str = ""
    proxy: str = ""
    force_ipv4: bool = True


@dataclass
class ProgressUpdate:
    """Real-time progress payload emitted to the UI."""

    status: str  # "preparing", "downloading", "processing", "finished", "cancelled", "error"
    percent: float = 0.0
    downloaded_bytes: Optional[int] = None
    total_bytes: Optional[int] = None
    speed: Optional[float] = None
    eta: Optional[float] = None
    current_item: int = 1
    total_items: int = 1
    current_title: str = ""
    filepath: str = ""
    message: str = ""


def build_format_selector(mode: str, video_quality: str, has_ffmpeg: bool) -> str:
    """Build a yt-dlp format selector string."""
    if mode == "audio":
        return "bestaudio/best"

    height_map = {
        "2160p": 2160,
        "1440p": 1440,
        "1080p": 1080,
        "720p": 720,
        "480p": 480,
        "360p": 360,
    }
    max_height = height_map.get(video_quality)

    if has_ffmpeg:
        if max_height is None:
            return "bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best"
        return (
            f"bestvideo[height<={max_height}][ext=mp4]+bestaudio[ext=m4a]/"
            f"bestvideo[height<={max_height}]+bestaudio/"
            f"best[height<={max_height}]/best"
        )

    # Fallback without FFmpeg: single-file progressive stream
    if max_height is None:
        return "best[ext=mp4]/best"
    return f"best[height<={max_height}][ext=mp4]/best[height<={max_height}]/best"


def format_playlist_items(indices: List[int]) -> str:
    """Compress 1-based sorted indices into yt-dlp playlist_items range syntax."""
    unique_sorted = sorted({i for i in indices if i > 0})
    if not unique_sorted:
        return ""

    ranges: List[str] = []
    start = prev = unique_sorted[0]
    for idx in unique_sorted[1:]:
        if idx == prev + 1:
            prev = idx
        else:
            ranges.append(f"{start}-{prev}" if start != prev else str(start))
            start = prev = idx
    ranges.append(f"{start}-{prev}" if start != prev else str(start))
    return ",".join(ranges)


def _apply_cookies(ydl_opts: dict[str, Any], cookies_from_browser: str) -> None:
    browser = (cookies_from_browser or "").strip().lower()
    if browser:
        ydl_opts["cookiesfrombrowser"] = (browser,)


def _apply_network_opts(
    ydl_opts: dict[str, Any], proxy: str = "", force_ipv4: bool = True
) -> None:
    ydl_opts["socket_timeout"] = 30
    ydl_opts["retries"] = 10
    ydl_opts["fragment_retries"] = 10
    ydl_opts["file_access_retries"] = 5
    if force_ipv4:
        ydl_opts["source_address"] = "0.0.0.0"
    clean_proxy = (proxy or "").strip()
    if clean_proxy:
        ydl_opts["proxy"] = clean_proxy


def fetch_media_info(
    url: str,
    cookies_from_browser: str = "",
    proxy: str = "",
    force_ipv4: bool = True,
) -> MediaInfo:
    """Fetch metadata for a YouTube video or playlist without downloading."""
    ydl_opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": "in_playlist",
        "skip_download": True,
        "ignoreerrors": True,
    }
    _apply_cookies(ydl_opts, cookies_from_browser)
    _apply_network_opts(ydl_opts, proxy=proxy, force_ipv4=force_ipv4)

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)

    if not info:
        raise ValueError("Не удалось получить информацию по ссылке. Проверьте URL.")

    is_playlist = info.get("_type") == "playlist" or "entries" in info
    title = info.get("title") or "Без названия"
    uploader = info.get("uploader") or info.get("channel") or ""
    thumbnail = info.get("thumbnail") or ""
    if not thumbnail and info.get("thumbnails"):
        thumbnail = info["thumbnails"][-1].get("url", "")

    entries: List[VideoEntry] = []
    if is_playlist:
        raw_entries = info.get("entries") or []
        for idx, entry in enumerate(raw_entries, start=1):
            if not entry:
                continue
            vid_id = entry.get("id") or ""
            entry_url = entry.get("url") or (
                f"https://www.youtube.com/watch?v={vid_id}" if vid_id else ""
            )
            if entry_url and not entry_url.startswith("http"):
                entry_url = f"https://www.youtube.com/watch?v={entry_url}"
            entry_thumb = entry.get("thumbnail") or ""
            if not entry_thumb and entry.get("thumbnails"):
                entry_thumb = entry["thumbnails"][-1].get("url", "")
            entries.append(
                VideoEntry(
                    index=idx,
                    video_id=vid_id,
                    title=entry.get("title") or f"Видео #{idx}",
                    url=entry_url,
                    duration=entry.get("duration"),
                    uploader=entry.get("uploader") or entry.get("channel") or uploader,
                    thumbnail=entry_thumb,
                )
            )
        if not thumbnail and entries:
            thumbnail = entries[0].thumbnail

    return MediaInfo(
        url=url,
        title=title,
        uploader=uploader,
        duration=info.get("duration"),
        thumbnail=thumbnail,
        is_playlist=is_playlist,
        entries=entries,
    )


def download_media(
    options: DownloadOptions,
    progress_cb: Callable[[ProgressUpdate], None],
    cancel_event: threading.Event,
) -> str:
    """Download a YouTube video, playlist, or MP3 audio track(s)."""
    ffmpeg_exe = find_ffmpeg(options.ffmpeg_path or None)
    has_ffmpeg = bool(ffmpeg_exe)

    if options.mode == "audio" and not has_ffmpeg:
        raise RuntimeError(
            "Для конвертации в MP3 требуется FFmpeg. "
            "Установите FFmpeg или укажите путь к ffmpeg.exe в настройках."
        )

    out_dir = Path(options.output_dir).expanduser()
    if options.is_playlist and options.playlist_subfolder and options.playlist_title:
        out_dir = out_dir / sanitize_filename(options.playlist_title)
    out_dir.mkdir(parents=True, exist_ok=True)

    if options.is_playlist:
        outtmpl = str(out_dir / "%(playlist_index)02d - %(title).120B.%(ext)s")
    else:
        outtmpl = str(out_dir / "%(title).120B.%(ext)s")

    total_items = (
        len(options.selected_indices)
        if options.is_playlist and options.selected_indices
        else 1
    )
    state = {
        "current_item": 1,
        "total_items": total_items,
        "last_filepath": str(out_dir),
        "current_title": options.playlist_title or "",
    }

    def check_cancelled() -> None:
        if cancel_event.is_set():
            raise DownloadCancelledError("Загрузка отменена пользователем.")

    def progress_hook(d: dict[str, Any]) -> None:
        check_cancelled()
        status = d.get("status")
        info_dict = d.get("info_dict") or {}
        if info_dict.get("title"):
            state["current_title"] = info_dict["title"]

        # Track playlist progress if available
        n_entries = info_dict.get("n_entries")
        if options.is_playlist:
            if options.selected_indices:
                state["total_items"] = len(options.selected_indices)
            elif n_entries:
                state["total_items"] = int(n_entries)

        if status == "downloading":
            downloaded = d.get("downloaded_bytes") or 0
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            percent = (downloaded / total * 100.0) if total else 0.0
            progress_cb(
                ProgressUpdate(
                    status="downloading",
                    percent=min(max(percent, 0.0), 100.0),
                    downloaded_bytes=downloaded,
                    total_bytes=total,
                    speed=d.get("speed"),
                    eta=d.get("eta"),
                    current_item=state["current_item"],
                    total_items=state["total_items"],
                    current_title=state["current_title"],
                    filepath=d.get("filename") or state["last_filepath"],
                )
            )
        elif status == "finished":
            if d.get("filename"):
                state["last_filepath"] = d["filename"]
            progress_cb(
                ProgressUpdate(
                    status="processing",
                    percent=100.0,
                    current_item=state["current_item"],
                    total_items=state["total_items"],
                    current_title=state["current_title"],
                    filepath=state["last_filepath"],
                    message="Обработка файла..." if has_ffmpeg else "Завершение...",
                )
            )
            if options.is_playlist and state["current_item"] < state["total_items"]:
                state["current_item"] += 1

    def postprocessor_hook(d: dict[str, Any]) -> None:
        check_cancelled()
        if d.get("status") == "finished":
            info_dict = d.get("info_dict") or {}
            final_path = info_dict.get("filepath")
            if final_path:
                state["last_filepath"] = final_path

    ydl_opts: dict[str, Any] = {
        "format": build_format_selector(options.mode, options.video_quality, has_ffmpeg),
        "outtmpl": outtmpl,
        "noplaylist": not options.is_playlist,
        "ignoreerrors": options.is_playlist,
        "quiet": True,
        "no_warnings": True,
        "progress_hooks": [progress_hook],
        "postprocessor_hooks": [postprocessor_hook],
        "windowsfilenames": True,
    }

    if ffmpeg_exe:
        ff_path = Path(ffmpeg_exe)
        ff_dir = str(ff_path.parent)
        if ff_dir not in os.environ.get("PATH", "").split(os.pathsep):
            os.environ["PATH"] = ff_dir + os.pathsep + os.environ.get("PATH", "")
        if ff_path.name.lower() in ("ffmpeg.exe", "ffmpeg"):
            ydl_opts["ffmpeg_location"] = ff_dir
        else:
            ydl_opts["ffmpeg_location"] = str(ff_path)

    if options.is_playlist and options.selected_indices:
        items_str = format_playlist_items(options.selected_indices)
        if items_str:
            ydl_opts["playlist_items"] = items_str

    postprocessors: list[dict[str, Any]] = []
    if options.mode == "audio":
        postprocessors.append(
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": options.audio_bitrate,
            }
        )
        postprocessors.append({"key": "FFmpegMetadata"})
        if options.embed_thumbnail:
            ydl_opts["writethumbnail"] = True
            postprocessors.append({"key": "EmbedThumbnail"})
    else:
        if has_ffmpeg:
            ydl_opts["merge_output_format"] = "mp4"

    if postprocessors:
        ydl_opts["postprocessors"] = postprocessors

    _apply_cookies(ydl_opts, options.cookies_from_browser)
    _apply_network_opts(ydl_opts, proxy=options.proxy, force_ipv4=options.force_ipv4)

    progress_cb(
        ProgressUpdate(
            status="preparing",
            percent=0.0,
            current_item=1,
            total_items=state["total_items"],
            current_title=state["current_title"],
            message="Подготовка загрузки...",
        )
    )

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            check_cancelled()
            ydl.download([options.url])
    except DownloadCancelledError:
        progress_cb(
            ProgressUpdate(
                status="cancelled",
                message="Загрузка отменена",
                current_item=state["current_item"],
                total_items=state["total_items"],
                current_title=state["current_title"],
            )
        )
        raise

    result_path = str(out_dir) if options.is_playlist else state["last_filepath"]
    progress_cb(
        ProgressUpdate(
            status="finished",
            percent=100.0,
            current_item=state["total_items"],
            total_items=state["total_items"],
            current_title=state["current_title"],
            filepath=result_path,
            message="Готово",
        )
    )
    return result_path
