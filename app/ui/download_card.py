"""Download queue item card widget."""

from __future__ import annotations

from typing import Callable, Optional

import customtkinter as ctk

from app.downloader import DownloadOptions, ProgressUpdate
from app.utils import format_bytes, format_eta, format_speed, open_path_in_explorer


class DownloadCard(ctk.CTkFrame):
    """Visual card representing one queued, active, or finished download job."""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        job_id: str,
        title: str,
        options: DownloadOptions,
        on_cancel: Callable[[str], None],
        on_retry: Callable[[str], None],
        on_remove: Callable[[str], None],
    ) -> None:
        super().__init__(master, corner_radius=12, border_width=1, border_color=("gray80", "gray26"))
        self.job_id = job_id
        self.options = options
        self.status = "queued"
        self.result_path: Optional[str] = None

        self._on_cancel = on_cancel
        self._on_retry = on_retry
        self._on_remove = on_remove

        # Top row: badge + title + action buttons
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=14, pady=(10, 4))

        badge_text = "MP3" if options.mode == "audio" else "MP4"
        if options.is_playlist:
            badge_text = f"ПЛЕЙЛИСТ · {badge_text}"
        badge_color = ("#7c3aed", "#6d28d9") if options.mode == "audio" else ("#2563eb", "#1d4ed8")

        ctk.CTkLabel(
            top,
            text=badge_text,
            font=ctk.CTkFont(size=11, weight="bold"),
            fg_color=badge_color,
            text_color="white",
            corner_radius=6,
            padx=8,
            pady=2,
        ).pack(side="left", padx=(0, 10))

        self._title_label = ctk.CTkLabel(
            top,
            text=title,
            font=ctk.CTkFont(size=13, weight="bold"),
            anchor="w",
        )
        self._title_label.pack(side="left", fill="x", expand=True)

        self._actions_frame = ctk.CTkFrame(top, fg_color="transparent")
        self._actions_frame.pack(side="right", padx=(8, 0))

        self._open_btn = ctk.CTkButton(
            self._actions_frame,
            text="Открыть",
            width=76,
            height=26,
            font=ctk.CTkFont(size=12),
            command=self._open_result,
        )
        self._retry_btn = ctk.CTkButton(
            self._actions_frame,
            text="Повтор",
            width=70,
            height=26,
            font=ctk.CTkFont(size=12),
            command=lambda: self._on_retry(self.job_id),
        )
        self._cancel_btn = ctk.CTkButton(
            self._actions_frame,
            text="Отмена",
            width=70,
            height=26,
            font=ctk.CTkFont(size=12),
            fg_color=("#dc2626", "#b91c1c"),
            hover_color=("#b91c1c", "#991b1b"),
            command=lambda: self._on_cancel(self.job_id),
        )
        self._remove_btn = ctk.CTkButton(
            self._actions_frame,
            text="✕",
            width=28,
            height=26,
            font=ctk.CTkFont(size=12),
            fg_color="transparent",
            text_color=("gray40", "gray70"),
            hover_color=("gray85", "gray25"),
            command=lambda: self._on_remove(self.job_id),
        )

        # Progress bar
        self._progress = ctk.CTkProgressBar(self, height=8, corner_radius=4)
        self._progress.set(0)
        self._progress.pack(fill="x", padx=14, pady=(4, 4))

        # Status & metrics row
        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.pack(fill="x", padx=14, pady=(0, 10))

        self._status_label = ctk.CTkLabel(
            bottom,
            text="В очереди...",
            font=ctk.CTkFont(size=12),
            text_color=("gray40", "gray70"),
            anchor="w",
        )
        self._status_label.pack(side="left", fill="x", expand=True)

        self._meta_label = ctk.CTkLabel(
            bottom,
            text="",
            font=ctk.CTkFont(size=12),
            text_color=("gray40", "gray70"),
            anchor="e",
        )
        self._meta_label.pack(side="right")

        self._refresh_buttons()

    def _refresh_buttons(self) -> None:
        for btn in (self._open_btn, self._retry_btn, self._cancel_btn, self._remove_btn):
            btn.pack_forget()

        if self.status in ("queued", "preparing", "downloading", "processing"):
            self._cancel_btn.pack(side="left", padx=(4, 0))
        elif self.status == "finished":
            self._open_btn.pack(side="left", padx=(4, 0))
            self._remove_btn.pack(side="left", padx=(4, 0))
        else:  # cancelled or error
            self._retry_btn.pack(side="left", padx=(4, 0))
            self._remove_btn.pack(side="left", padx=(4, 0))

    def _open_result(self) -> None:
        target = self.result_path or self.options.output_dir
        open_path_in_explorer(target)

    def update_progress(self, update: ProgressUpdate) -> None:
        self.status = update.status
        if update.filepath:
            self.result_path = update.filepath

        if update.status == "preparing":
            self._progress.set(0)
            self._status_label.configure(
                text=update.message or "Подготовка...",
                text_color=("gray40", "gray70"),
            )
            self._meta_label.configure(text="")
        elif update.status == "downloading":
            self._progress.set(update.percent / 100.0)
            item_prefix = (
                f"[{update.current_item}/{update.total_items}] "
                if self.options.is_playlist and update.total_items > 1
                else ""
            )
            title_part = update.current_title[:48] if update.current_title else "Загрузка..."
            self._status_label.configure(
                text=f"{item_prefix}{title_part}",
                text_color=("gray30", "gray80"),
            )
            parts = [f"{update.percent:.1f}%"]
            if update.total_bytes:
                parts.append(
                    f"{format_bytes(update.downloaded_bytes)} / {format_bytes(update.total_bytes)}"
                )
            if update.speed:
                parts.append(format_speed(update.speed))
            if update.eta is not None:
                parts.append(f"ETA {format_eta(update.eta)}")
            self._meta_label.configure(text=" · ".join(parts))
        elif update.status == "processing":
            self._progress.set(1.0)
            self._status_label.configure(
                text=update.message or "Обработка (FFmpeg)...",
                text_color=("#2563eb", "#60a5fa"),
            )
            self._meta_label.configure(text="100%")
        elif update.status == "finished":
            self._progress.set(1.0)
            self._status_label.configure(
                text="Загрузка завершена",
                text_color=("#15803d", "#4ade80"),
            )
            self._meta_label.configure(text="Готово")
        elif update.status == "cancelled":
            self._status_label.configure(
                text="Отменено",
                text_color=("#b45309", "#fbbf24"),
            )
            self._meta_label.configure(text="")
        elif update.status == "error":
            self._status_label.configure(
                text=f"Ошибка: {update.message[:110]}",
                text_color=("#dc2626", "#f87171"),
            )
            self._meta_label.configure(text="")

        self._refresh_buttons()
