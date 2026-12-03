"""Main desktop application window for YT Downloader."""

from __future__ import annotations

import io
import queue
import threading
import urllib.request
import uuid
from dataclasses import dataclass
from tkinter import filedialog, messagebox
from typing import Dict, List, Optional, Set

import customtkinter as ctk
from PIL import Image

from app import APP_NAME, __version__
from app.config import AppSettings, SettingsManager
from app.downloader import (
    AUDIO_BITRATES,
    VIDEO_QUALITIES,
    DownloadCancelledError,
    DownloadOptions,
    MediaInfo,
    ProgressUpdate,
    download_media,
    fetch_media_info,
)
from app.ui.download_card import DownloadCard
from app.ui.playlist_dialog import PlaylistDialog
from app.ui.settings_dialog import SettingsDialog
from app.utils import (
    find_ffmpeg,
    format_duration,
    has_playlist_param,
    is_playlist_url,
    is_valid_youtube_url,
    open_path_in_explorer,
)


@dataclass
class _QueuedJob:
    job_id: str
    title: str
    options: DownloadOptions
    cancel_event: threading.Event


class MainWindow(ctk.CTk):
    """Primary ergonomic desktop window for downloading YouTube videos, playlists, and MP3s."""

    def __init__(self) -> None:
        super().__init__()

        self._settings_mgr = SettingsManager()
        self._settings: AppSettings = self._settings_mgr.settings

        ctk.set_appearance_mode(self._settings.theme)
        ctk.set_default_color_theme("blue")

        self.title(f"{APP_NAME} v{__version__}")
        self.geometry("920x740")
        self.minsize(780, 620)

        self._current_info: Optional[MediaInfo] = None
        self._selected_playlist_indices: Set[int] = set()
        self._thumb_image: Optional[ctk.CTkImage] = None

        self._jobs: Dict[str, _QueuedJob] = {}
        self._cards: Dict[str, DownloadCard] = {}
        self._job_queue: queue.Queue[str] = queue.Queue()
        self._active_job_id: Optional[str] = None
        self._shutdown_event = threading.Event()

        self._build_ui()
        self._refresh_ffmpeg_badge()
        self._sync_mode_ui()

        self._worker_thread = threading.Thread(target=self._queue_worker, daemon=True)
        self._worker_thread.start()

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        # 1. Header bar
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=22, pady=(16, 10))

        title_box = ctk.CTkFrame(header, fg_color="transparent")
        title_box.pack(side="left")

        ctk.CTkLabel(
            title_box,
            text=APP_NAME,
            font=ctk.CTkFont(size=22, weight="bold"),
        ).pack(side="left")

        ctk.CTkLabel(
            title_box,
            text="  Видео · Плейлисты · MP3",
            font=ctk.CTkFont(size=13),
            text_color=("gray45", "gray65"),
        ).pack(side="left", pady=(4, 0))

        right_header = ctk.CTkFrame(header, fg_color="transparent")
        right_header.pack(side="right")

        self._ffmpeg_badge = ctk.CTkButton(
            right_header,
            text="FFmpeg: проверка...",
            height=30,
            corner_radius=15,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._open_settings,
        )
        self._ffmpeg_badge.pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            right_header,
            text="Настройки",
            width=100,
            height=30,
            fg_color=("gray82", "gray25"),
            text_color=("gray10", "gray95"),
            hover_color=("gray72", "gray34"),
            command=self._open_settings,
        ).pack(side="left")

        # 2. URL Input Card
        url_card = ctk.CTkFrame(self, corner_radius=14)
        url_card.pack(fill="x", padx=22, pady=(0, 12))

        url_inner = ctk.CTkFrame(url_card, fg_color="transparent")
        url_inner.pack(fill="x", padx=16, pady=14)

        self._url_var = ctk.StringVar()
        self._url_entry = ctk.CTkEntry(
            url_inner,
            textvariable=self._url_var,
            placeholder_text="Вставьте ссылку на видео или плейлист YouTube...",
            height=40,
            font=ctk.CTkFont(size=14),
        )
        self._url_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self._url_entry.bind("<Return>", lambda _e: self._analyze_url())

        ctk.CTkButton(
            url_inner,
            text="Вставить",
            width=95,
            height=40,
            fg_color=("gray80", "gray28"),
            text_color=("gray10", "gray95"),
            hover_color=("gray70", "gray36"),
            command=self._paste_url,
        ).pack(side="left", padx=(0, 8))

        self._analyze_btn = ctk.CTkButton(
            url_inner,
            text="Проверить",
            width=115,
            height=40,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._analyze_url,
        )
        self._analyze_btn.pack(side="left")

        # 3. Preview & Options Card
        opts_card = ctk.CTkFrame(self, corner_radius=14)
        opts_card.pack(fill="x", padx=22, pady=(0, 12))

        # 3a. Preview strip
        preview_row = ctk.CTkFrame(opts_card, fg_color="transparent")
        preview_row.pack(fill="x", padx=16, pady=(14, 10))

        self._thumb_label = ctk.CTkLabel(
            preview_row,
            text="YouTube",
            width=144,
            height=81,
            corner_radius=8,
            fg_color=("gray84", "gray20"),
            text_color=("gray45", "gray60"),
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        self._thumb_label.pack(side="left", padx=(0, 14))

        info_col = ctk.CTkFrame(preview_row, fg_color="transparent")
        info_col.pack(side="left", fill="both", expand=True)

        self._preview_title = ctk.CTkLabel(
            info_col,
            text="Вставьте ссылку и нажмите «Проверить» или сразу «Скачать»",
            font=ctk.CTkFont(size=15, weight="bold"),
            anchor="w",
            wraplength=560,
            justify="left",
        )
        self._preview_title.pack(fill="x")

        self._preview_meta = ctk.CTkLabel(
            info_col,
            text="Поддерживаются отдельные видео, Shorts, целые плейлисты и конвертация в MP3.",
            font=ctk.CTkFont(size=12),
            text_color=("gray45", "gray65"),
            anchor="w",
        )
        self._preview_meta.pack(fill="x", pady=(4, 6))

        playlist_bar = ctk.CTkFrame(info_col, fg_color="transparent")
        playlist_bar.pack(fill="x")

        self._playlist_pick_btn = ctk.CTkButton(
            playlist_bar,
            text="Выбрать ролики...",
            width=150,
            height=28,
            font=ctk.CTkFont(size=12),
            fg_color=("gray80", "gray28"),
            text_color=("gray10", "gray95"),
            hover_color=("gray70", "gray36"),
            command=self._open_playlist_dialog,
        )
        # Shown only when a playlist is loaded

        self._download_playlist_var = ctk.BooleanVar(value=False)
        self._download_playlist_cb = ctk.CTkCheckBox(
            playlist_bar,
            text="Скачать весь плейлист",
            variable=self._download_playlist_var,
            font=ctk.CTkFont(size=12),
        )

        # Divider
        ctk.CTkFrame(opts_card, height=1, fg_color=("gray82", "gray25")).pack(
            fill="x", padx=16, pady=(2, 10)
        )

        # 3b. Format & Quality controls
        controls_row = ctk.CTkFrame(opts_card, fg_color="transparent")
        controls_row.pack(fill="x", padx=16, pady=(0, 10))

        self._mode_var = ctk.StringVar(
            value="Аудио (MP3)" if self._settings.default_mode == "audio" else "Видео (MP4)"
        )
        self._mode_seg = ctk.CTkSegmentedButton(
            controls_row,
            values=["Видео (MP4)", "Аудио (MP3)"],
            variable=self._mode_var,
            height=36,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=lambda _v: self._sync_mode_ui(),
        )
        self._mode_seg.pack(side="left", padx=(0, 14))

        self._quality_label = ctk.CTkLabel(
            controls_row, text="Качество:", font=ctk.CTkFont(size=13)
        )
        self._quality_label.pack(side="left", padx=(0, 6))

        self._video_quality_var = ctk.StringVar(
            value=self._quality_label_for_code(self._settings.video_quality)
        )
        self._video_quality_menu = ctk.CTkOptionMenu(
            controls_row,
            values=[label for label, _ in VIDEO_QUALITIES],
            variable=self._video_quality_var,
            width=165,
            height=36,
        )

        self._audio_bitrate_var = ctk.StringVar(
            value=self._bitrate_label_for_code(self._settings.audio_bitrate)
        )
        self._audio_bitrate_menu = ctk.CTkOptionMenu(
            controls_row,
            values=[label for label, _ in AUDIO_BITRATES],
            variable=self._audio_bitrate_var,
            width=175,
            height=36,
        )

        self._subfolder_var = ctk.BooleanVar(value=self._settings.playlist_subfolder)
        ctk.CTkCheckBox(
            controls_row,
            text="Папка для плейлиста",
            variable=self._subfolder_var,
            font=ctk.CTkFont(size=12),
        ).pack(side="right", padx=(10, 0))

        self._embed_thumb_var = ctk.BooleanVar(value=self._settings.embed_thumbnail)
        self._embed_thumb_cb = ctk.CTkCheckBox(
            controls_row,
            text="Обложка в MP3",
            variable=self._embed_thumb_var,
            font=ctk.CTkFont(size=12),
        )

        # 3c. Destination folder & Download button
        dest_row = ctk.CTkFrame(opts_card, fg_color="transparent")
        dest_row.pack(fill="x", padx=16, pady=(0, 14))

        ctk.CTkLabel(dest_row, text="Папка:", font=ctk.CTkFont(size=13)).pack(
            side="left", padx=(0, 8)
        )

        self._dir_var = ctk.StringVar(value=self._settings.download_dir)
        ctk.CTkEntry(dest_row, textvariable=self._dir_var, height=36).pack(
            side="left", fill="x", expand=True, padx=(0, 8)
        )

        ctk.CTkButton(
            dest_row,
            text="Выбрать",
            width=86,
            height=36,
            fg_color=("gray80", "gray28"),
            text_color=("gray10", "gray95"),
            hover_color=("gray70", "gray36"),
            command=self._choose_folder,
        ).pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            dest_row,
            text="Открыть",
            width=82,
            height=36,
            fg_color=("gray80", "gray28"),
            text_color=("gray10", "gray95"),
            hover_color=("gray70", "gray36"),
            command=lambda: open_path_in_explorer(self._dir_var.get()),
        ).pack(side="left", padx=(0, 12))

        self._download_btn = ctk.CTkButton(
            dest_row,
            text="Скачать",
            width=140,
            height=38,
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color=("#16a34a", "#15803d"),
            hover_color=("#15803d", "#166534"),
            command=self._enqueue_current,
        )
        self._download_btn.pack(side="right")

        # 4. Downloads / Queue Panel
        queue_header = ctk.CTkFrame(self, fg_color="transparent")
        queue_header.pack(fill="x", padx=22, pady=(2, 6))

        ctk.CTkLabel(
            queue_header,
            text="Загрузки",
            font=ctk.CTkFont(size=15, weight="bold"),
        ).pack(side="left")

        ctk.CTkButton(
            queue_header,
            text="Очистить завершённые",
            width=165,
            height=28,
            font=ctk.CTkFont(size=12),
            fg_color="transparent",
            border_width=1,
            text_color=("gray30", "gray80"),
            command=self._clear_completed,
        ).pack(side="right")

        self._queue_scroll = ctk.CTkScrollableFrame(self, corner_radius=14)
        self._queue_scroll.pack(fill="both", expand=True, padx=22, pady=(0, 18))

        self._empty_label = ctk.CTkLabel(
            self._queue_scroll,
            text="Очередь загрузок пуста",
            font=ctk.CTkFont(size=13),
            text_color=("gray50", "gray60"),
        )
        self._empty_label.pack(pady=40)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _quality_label_for_code(code: str) -> str:
        return next((lbl for lbl, c in VIDEO_QUALITIES if c == code), VIDEO_QUALITIES[3][0])

    @staticmethod
    def _quality_code_for_label(label: str) -> str:
        return next((c for lbl, c in VIDEO_QUALITIES if lbl == label), "1080p")

    @staticmethod
    def _bitrate_label_for_code(code: str) -> str:
        return next((lbl for lbl, c in AUDIO_BITRATES if c == code), AUDIO_BITRATES[0][0])

    @staticmethod
    def _bitrate_code_for_label(label: str) -> str:
        return next((c for lbl, c in AUDIO_BITRATES if lbl == label), "320")

    def _is_audio_mode(self) -> bool:
        return self._mode_var.get() == "Аудио (MP3)"

    def _sync_mode_ui(self) -> None:
        self._video_quality_menu.pack_forget()
        self._audio_bitrate_menu.pack_forget()
        self._embed_thumb_cb.pack_forget()

        if self._is_audio_mode():
            self._quality_label.configure(text="Битрейт:")
            self._audio_bitrate_menu.pack(side="left")
            self._embed_thumb_cb.pack(side="right", padx=(10, 0))
        else:
            self._quality_label.configure(text="Качество:")
            self._video_quality_menu.pack(side="left")

    def _refresh_ffmpeg_badge(self) -> None:
        ff = find_ffmpeg(self._settings.ffmpeg_path or None)
        if ff:
            self._ffmpeg_badge.configure(
                text="FFmpeg: готов",
                fg_color=("#15803d", "#166534"),
                hover_color=("#166534", "#14532d"),
            )
        else:
            self._ffmpeg_badge.configure(
                text="FFmpeg не найден",
                fg_color=("#b45309", "#92400e"),
                hover_color=("#92400e", "#78350f"),
            )

    # ------------------------------------------------------------------
    # User Actions
    # ------------------------------------------------------------------
    def _paste_url(self) -> None:
        try:
            text = self.clipboard_get().strip()
        except Exception:
            return
        if text:
            self._url_var.set(text)
            if is_valid_youtube_url(text):
                self._analyze_url()

    def _choose_folder(self) -> None:
        folder = filedialog.askdirectory(initialdir=self._dir_var.get() or None)
        if folder:
            self._dir_var.set(folder)
            self._settings.download_dir = folder
            self._settings_mgr.save()

    def _open_settings(self) -> None:
        SettingsDialog(self, self._settings, self._on_settings_saved)

    def _on_settings_saved(self, updated: AppSettings) -> None:
        self._settings = updated
        self._settings_mgr.save(updated)
        self._dir_var.set(updated.download_dir)
        ctk.set_appearance_mode(updated.theme)
        self._refresh_ffmpeg_badge()

    def _analyze_url(self) -> None:
        url = self._url_var.get().strip()
        if not is_valid_youtube_url(url):
            messagebox.showwarning(
                APP_NAME,
                "Введите корректную ссылку на видео или плейлист YouTube.",
            )
            return

        self._analyze_btn.configure(state="disabled", text="Анализ...")
        self._preview_title.configure(text="Получение информации о ссылке...")
        self._preview_meta.configure(text="Пожалуйста, подождите...")
        self._playlist_pick_btn.pack_forget()
        self._download_playlist_cb.pack_forget()

        def worker() -> None:
            try:
                info = fetch_media_info(
                    url,
                    cookies_from_browser=self._settings.cookies_from_browser,
                    proxy=self._settings.proxy,
                    force_ipv4=self._settings.force_ipv4,
                )
                self.after(0, lambda: self._on_info_loaded(info))
            except Exception as exc:
                msg = str(exc)
                self.after(0, lambda: self._on_info_error(msg))

        threading.Thread(target=worker, daemon=True).start()

    def _on_info_loaded(self, info: MediaInfo) -> None:
        self._analyze_btn.configure(state="normal", text="Проверить")
        self._current_info = info
        self._preview_title.configure(text=info.title)

        if info.is_playlist:
            self._selected_playlist_indices = {e.index for e in info.entries}
            self._download_playlist_var.set(True)
            self._preview_meta.configure(
                text=f"Плейлист · {len(info.entries)} видео"
                + (f" · {info.uploader}" if info.uploader else "")
            )
            self._playlist_pick_btn.configure(
                text=f"Выбрать ролики ({len(info.entries)}/{len(info.entries)})"
            )
            self._playlist_pick_btn.pack(side="left", padx=(0, 10))
            self._download_playlist_cb.pack(side="left")
        else:
            self._selected_playlist_indices = set()
            self._download_playlist_var.set(False)
            meta_parts = []
            if info.uploader:
                meta_parts.append(info.uploader)
            if info.duration:
                meta_parts.append(f"Длительность: {format_duration(info.duration)}")
            self._preview_meta.configure(text=" · ".join(meta_parts) or "Видео YouTube")
            if has_playlist_param(info.url):
                self._download_playlist_cb.pack(side="left")

        if info.thumbnail:
            threading.Thread(
                target=self._load_thumbnail, args=(info.thumbnail,), daemon=True
            ).start()

    def _on_info_error(self, message: str) -> None:
        self._analyze_btn.configure(state="normal", text="Проверить")
        self._preview_title.configure(text="Не удалось получить данные")
        self._preview_meta.configure(text=message[:120])

    def _load_thumbnail(self, thumb_url: str) -> None:
        try:
            req = urllib.request.Request(
                thumb_url, headers={"User-Agent": "Mozilla/5.0"}
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = resp.read()
            img = Image.open(io.BytesIO(data)).convert("RGB")
            img.thumbnail((144, 81), Image.Resampling.LANCZOS)
            ctk_img = ctk.CTkImage(light_image=img, dark_image=img, size=img.size)
            self.after(0, lambda: self._set_thumbnail(ctk_img))
        except Exception:
            pass

    def _set_thumbnail(self, ctk_img: ctk.CTkImage) -> None:
        self._thumb_image = ctk_img
        self._thumb_label.configure(image=ctk_img, text="")

    def _open_playlist_dialog(self) -> None:
        if not self._current_info or not self._current_info.entries:
            return
        PlaylistDialog(
            self,
            playlist_title=self._current_info.title,
            entries=self._current_info.entries,
            selected_indices=self._selected_playlist_indices,
            on_confirm=self._on_playlist_selection_updated,
        )

    def _on_playlist_selection_updated(self, chosen: List[int]) -> None:
        self._selected_playlist_indices = set(chosen)
        total = len(self._current_info.entries) if self._current_info else 0
        self._playlist_pick_btn.configure(text=f"Выбрать ролики ({len(chosen)}/{total})")

    # ------------------------------------------------------------------
    # Queue Management
    # ------------------------------------------------------------------
    def _enqueue_current(self) -> None:
        url = self._url_var.get().strip()
        if not is_valid_youtube_url(url):
            messagebox.showwarning(
                APP_NAME,
                "Введите корректную ссылку на видео или плейлист YouTube.",
            )
            return

        mode = "audio" if self._is_audio_mode() else "video"
        if mode == "audio" and not find_ffmpeg(self._settings.ffmpeg_path or None):
            messagebox.showerror(
                APP_NAME,
                "Для сохранения в MP3 требуется FFmpeg.\n"
                "Установите FFmpeg или укажите путь к ffmpeg.exe в «Настройки».",
            )
            return

        info = (
            self._current_info
            if self._current_info and self._current_info.url == url
            else None
        )
        want_playlist = (
            self._download_playlist_var.get()
            if info is not None
            else is_playlist_url(url)
        )

        selected_indices: Optional[List[int]] = None
        if want_playlist and info and info.is_playlist:
            if not self._selected_playlist_indices:
                messagebox.showwarning(
                    APP_NAME, "Выберите хотя бы один ролик в плейлисте."
                )
                return
            selected_indices = sorted(self._selected_playlist_indices)

        # Persist user's last choices
        self._settings.default_mode = mode
        self._settings.video_quality = self._quality_code_for_label(
            self._video_quality_var.get()
        )
        self._settings.audio_bitrate = self._bitrate_code_for_label(
            self._audio_bitrate_var.get()
        )
        self._settings.download_dir = self._dir_var.get().strip() or self._settings.download_dir
        self._settings.playlist_subfolder = self._subfolder_var.get()
        self._settings.embed_thumbnail = self._embed_thumb_var.get()
        self._settings_mgr.save()

        title = info.title if info else url
        options = DownloadOptions(
            url=url,
            mode=mode,
            output_dir=self._settings.download_dir,
            video_quality=self._settings.video_quality,
            audio_bitrate=self._settings.audio_bitrate,
            is_playlist=want_playlist,
            playlist_title=info.title if (info and want_playlist) else "",
            selected_indices=selected_indices,
            playlist_subfolder=self._settings.playlist_subfolder,
            embed_thumbnail=self._settings.embed_thumbnail,
            ffmpeg_path=self._settings.ffmpeg_path,
            cookies_from_browser=self._settings.cookies_from_browser,
            proxy=self._settings.proxy,
            force_ipv4=self._settings.force_ipv4,
        )

        self._add_job(title, options)

    def _add_job(self, title: str, options: DownloadOptions) -> None:
        if self._empty_label.winfo_ismapped():
            self._empty_label.pack_forget()

        job_id = str(uuid.uuid4())
        job = _QueuedJob(
            job_id=job_id,
            title=title,
            options=options,
            cancel_event=threading.Event(),
        )
        card = DownloadCard(
            self._queue_scroll,
            job_id=job_id,
            title=title,
            options=options,
            on_cancel=self._cancel_job,
            on_retry=self._retry_job,
            on_remove=self._remove_job,
        )
        card.pack(fill="x", pady=(0, 8))

        self._jobs[job_id] = job
        self._cards[job_id] = card
        self._job_queue.put(job_id)

    def _cancel_job(self, job_id: str) -> None:
        job = self._jobs.get(job_id)
        if not job:
            return
        job.cancel_event.set()
        if self._active_job_id != job_id:
            card = self._cards.get(job_id)
            if card:
                card.update_progress(ProgressUpdate(status="cancelled"))

    def _retry_job(self, job_id: str) -> None:
        job = self._jobs.get(job_id)
        card = self._cards.get(job_id)
        if not job or not card:
            return
        job.cancel_event.clear()
        card.update_progress(ProgressUpdate(status="preparing", message="В очереди..."))
        card.status = "queued"
        self._job_queue.put(job_id)

    def _remove_job(self, job_id: str) -> None:
        card = self._cards.pop(job_id, None)
        self._jobs.pop(job_id, None)
        if card:
            card.destroy()
        if not self._cards:
            self._empty_label.pack(pady=40)

    def _clear_completed(self) -> None:
        removable = [
            jid
            for jid, card in list(self._cards.items())
            if card.status in ("finished", "cancelled", "error")
        ]
        for jid in removable:
            self._remove_job(jid)

    def _queue_worker(self) -> None:
        while not self._shutdown_event.is_set():
            try:
                job_id = self._job_queue.get(timeout=0.3)
            except queue.Empty:
                continue

            job = self._jobs.get(job_id)
            if not job or job.cancel_event.is_set():
                self._job_queue.task_done()
                continue

            self._active_job_id = job_id

            def on_progress(update: ProgressUpdate, jid: str = job_id) -> None:
                self.after(0, lambda: self._dispatch_progress(jid, update))

            try:
                download_media(job.options, on_progress, job.cancel_event)
            except DownloadCancelledError:
                pass
            except Exception as exc:
                err_msg = str(exc)
                self.after(
                    0,
                    lambda jid=job_id, msg=err_msg: self._dispatch_progress(
                        jid, ProgressUpdate(status="error", message=msg)
                    ),
                )
            finally:
                self._active_job_id = None
                self._job_queue.task_done()

    def _dispatch_progress(self, job_id: str, update: ProgressUpdate) -> None:
        card = self._cards.get(job_id)
        if card:
            card.update_progress(update)

    def _on_close(self) -> None:
        self._shutdown_event.set()
        for job in self._jobs.values():
            job.cancel_event.set()
        self.destroy()
