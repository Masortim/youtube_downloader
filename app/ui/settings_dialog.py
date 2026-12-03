"""Settings dialog for configuring FFmpeg, default folder, theme, and browser cookies."""

from __future__ import annotations

from tkinter import filedialog
from typing import Callable

import customtkinter as ctk

from app.config import AppSettings
from app.utils import find_ffmpeg

BROWSER_OPTIONS = [
    ("Не использовать", ""),
    ("Chrome", "chrome"),
    ("Edge", "edge"),
    ("Firefox", "firefox"),
    ("Brave", "brave"),
    ("Opera", "opera"),
]


class SettingsDialog(ctk.CTkToplevel):
    """Modal dialog for editing application settings."""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        settings: AppSettings,
        on_save: Callable[[AppSettings], None],
    ) -> None:
        super().__init__(master)
        self.title("Настройки")
        self.geometry("560x530")
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()

        self._settings = settings
        self._on_save = on_save

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=24, pady=20)

        # Default download folder
        ctk.CTkLabel(
            body, text="Папка загрузок по умолчанию", font=ctk.CTkFont(weight="bold")
        ).pack(anchor="w")
        dir_row = ctk.CTkFrame(body, fg_color="transparent")
        dir_row.pack(fill="x", pady=(4, 14))

        self._dir_var = ctk.StringVar(value=settings.download_dir)
        ctk.CTkEntry(dir_row, textvariable=self._dir_var, height=34).pack(
            side="left", fill="x", expand=True, padx=(0, 8)
        )
        ctk.CTkButton(
            dir_row, text="Обзор...", width=90, height=34, command=self._browse_dir
        ).pack(side="right")

        # FFmpeg path
        ctk.CTkLabel(
            body,
            text="Путь к FFmpeg (необязательно, определяется автоматически)",
            font=ctk.CTkFont(weight="bold"),
        ).pack(anchor="w")
        ff_row = ctk.CTkFrame(body, fg_color="transparent")
        ff_row.pack(fill="x", pady=(4, 4))

        self._ffmpeg_var = ctk.StringVar(value=settings.ffmpeg_path)
        ctk.CTkEntry(
            ff_row,
            textvariable=self._ffmpeg_var,
            placeholder_text="Автоопределение (PATH / imageio-ffmpeg)",
            height=34,
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(
            ff_row, text="Обзор...", width=90, height=34, command=self._browse_ffmpeg
        ).pack(side="right")

        detected = find_ffmpeg(settings.ffmpeg_path or None)
        status_text = (
            f"Найден: {detected}"
            if detected
            else "FFmpeg не найден — нужен для MP3 и видео выше 720p"
        )
        self._ff_status = ctk.CTkLabel(
            body,
            text=status_text,
            font=ctk.CTkFont(size=11),
            text_color=("#15803d", "#4ade80") if detected else ("#b45309", "#fbbf24"),
            anchor="w",
        )
        self._ff_status.pack(fill="x", pady=(0, 14))

        # Browser cookies
        ctk.CTkLabel(
            body,
            text="Cookies из браузера (для видео с ограничением возраста)",
            font=ctk.CTkFont(weight="bold"),
        ).pack(anchor="w")
        current_browser_label = next(
            (label for label, val in BROWSER_OPTIONS if val == settings.cookies_from_browser),
            BROWSER_OPTIONS[0][0],
        )
        self._browser_var = ctk.StringVar(value=current_browser_label)
        ctk.CTkOptionMenu(
            body,
            values=[label for label, _ in BROWSER_OPTIONS],
            variable=self._browser_var,
            height=34,
        ).pack(fill="x", pady=(4, 14))

        # Proxy & Network
        ctk.CTkLabel(
            body,
            text="Прокси (необязательно, например http://127.0.0.1:10809 или socks5://...)",
            font=ctk.CTkFont(weight="bold"),
        ).pack(anchor="w")
        self._proxy_var = ctk.StringVar(value=settings.proxy)
        ctk.CTkEntry(
            body,
            textvariable=self._proxy_var,
            placeholder_text="Оставьте пустым для прямого подключения",
            height=34,
        ).pack(fill="x", pady=(4, 8))

        self._ipv4_var = ctk.BooleanVar(value=settings.force_ipv4)
        ctk.CTkCheckBox(
            body,
            text="Принудительно использовать IPv4 (помогает при ошибках timed out)",
            variable=self._ipv4_var,
            font=ctk.CTkFont(size=12),
        ).pack(anchor="w", pady=(0, 14))

        # Theme
        ctk.CTkLabel(
            body, text="Тема оформления", font=ctk.CTkFont(weight="bold")
        ).pack(anchor="w")
        theme_map = {"dark": "Тёмная", "light": "Светлая", "system": "Системная"}
        self._theme_var = ctk.StringVar(value=theme_map.get(settings.theme, "Тёмная"))
        ctk.CTkSegmentedButton(
            body,
            values=["Тёмная", "Светлая", "Системная"],
            variable=self._theme_var,
        ).pack(fill="x", pady=(4, 18))

        # Footer
        footer = ctk.CTkFrame(body, fg_color="transparent")
        footer.pack(fill="x", side="bottom")

        ctk.CTkButton(
            footer,
            text="Отмена",
            width=100,
            height=36,
            fg_color="transparent",
            border_width=1,
            text_color=("gray20", "gray85"),
            command=self.destroy,
        ).pack(side="right", padx=(8, 0))

        ctk.CTkButton(
            footer,
            text="Сохранить",
            width=120,
            height=36,
            command=self._save,
        ).pack(side="right")

    def _browse_dir(self) -> None:
        folder = filedialog.askdirectory(initialdir=self._dir_var.get() or None)
        if folder:
            self._dir_var.set(folder)

    def _browse_ffmpeg(self) -> None:
        path = filedialog.askopenfilename(
            title="Выберите ffmpeg.exe",
            filetypes=[("FFmpeg executable", "ffmpeg.exe ffmpeg"), ("All files", "*.*")],
        )
        if path:
            self._ffmpeg_var.set(path)
            self._ff_status.configure(
                text=f"Выбран: {path}", text_color=("#15803d", "#4ade80")
            )

    def _save(self) -> None:
        theme_reverse = {"Тёмная": "dark", "Светлая": "light", "Системная": "system"}
        browser_val = next(
            (val for label, val in BROWSER_OPTIONS if label == self._browser_var.get()),
            "",
        )
        self._settings.download_dir = self._dir_var.get().strip() or self._settings.download_dir
        self._settings.ffmpeg_path = self._ffmpeg_var.get().strip()
        self._settings.cookies_from_browser = browser_val
        self._settings.proxy = self._proxy_var.get().strip()
        self._settings.force_ipv4 = self._ipv4_var.get()
        self._settings.theme = theme_reverse.get(self._theme_var.get(), "dark")
        self._on_save(self._settings)
        self.destroy()
