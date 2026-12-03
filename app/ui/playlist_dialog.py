"""Modal dialog for selecting specific videos from a YouTube playlist."""

from __future__ import annotations

from typing import Callable, List, Set

import customtkinter as ctk

from app.downloader import VideoEntry
from app.utils import format_duration


class PlaylistDialog(ctk.CTkToplevel):
    """Allow the user to filter and select which playlist videos to download."""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        playlist_title: str,
        entries: List[VideoEntry],
        selected_indices: Set[int],
        on_confirm: Callable[[List[int]], None],
    ) -> None:
        super().__init__(master)
        self.title("Выбор роликов из плейлиста")
        self.geometry("680x540")
        self.minsize(540, 400)
        self.transient(master)
        self.grab_set()

        self._entries = entries
        self._on_confirm = on_confirm
        self._vars: dict[int, ctk.BooleanVar] = {}
        self._rows: list[tuple[VideoEntry, ctk.CTkFrame]] = []

        # Header
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(16, 8))

        ctk.CTkLabel(
            header,
            text=playlist_title,
            font=ctk.CTkFont(size=16, weight="bold"),
            anchor="w",
        ).pack(fill="x")

        self._count_label = ctk.CTkLabel(
            header,
            text="",
            font=ctk.CTkFont(size=12),
            text_color=("gray40", "gray70"),
            anchor="w",
        )
        self._count_label.pack(fill="x", pady=(2, 0))

        # Toolbar: search + select all/none
        toolbar = ctk.CTkFrame(self, fg_color="transparent")
        toolbar.pack(fill="x", padx=20, pady=(0, 8))

        self._search_var = ctk.StringVar()
        self._search_var.trace_add("write", lambda *_: self._apply_filter())
        search_entry = ctk.CTkEntry(
            toolbar,
            textvariable=self._search_var,
            placeholder_text="Поиск по названию...",
            height=34,
        )
        search_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))

        ctk.CTkButton(
            toolbar,
            text="Выбрать все",
            width=110,
            height=34,
            fg_color=("gray80", "gray28"),
            text_color=("gray10", "gray95"),
            hover_color=("gray70", "gray36"),
            command=self._select_all,
        ).pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            toolbar,
            text="Снять все",
            width=100,
            height=34,
            fg_color=("gray80", "gray28"),
            text_color=("gray10", "gray95"),
            hover_color=("gray70", "gray36"),
            command=self._deselect_all,
        ).pack(side="left")

        # Scrollable list of entries
        self._scroll = ctk.CTkScrollableFrame(self, corner_radius=10)
        self._scroll.pack(fill="both", expand=True, padx=20, pady=(0, 12))

        for entry in entries:
            var = ctk.BooleanVar(value=(entry.index in selected_indices))
            var.trace_add("write", lambda *_: self._update_count())
            self._vars[entry.index] = var

            row = ctk.CTkFrame(self._scroll, fg_color="transparent")
            row.pack(fill="x", pady=3)

            cb = ctk.CTkCheckBox(
                row,
                text=f"{entry.index:02d}. {entry.title}",
                variable=var,
                font=ctk.CTkFont(size=13),
            )
            cb.pack(side="left", fill="x", expand=True, padx=(4, 8))

            dur_text = format_duration(entry.duration)
            ctk.CTkLabel(
                row,
                text=dur_text,
                font=ctk.CTkFont(size=12),
                text_color=("gray45", "gray65"),
                width=55,
                anchor="e",
            ).pack(side="right", padx=(0, 6))

            self._rows.append((entry, row))

        # Footer buttons
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(fill="x", padx=20, pady=(0, 16))

        ctk.CTkButton(
            footer,
            text="Отмена",
            width=110,
            height=36,
            fg_color="transparent",
            border_width=1,
            text_color=("gray20", "gray85"),
            command=self.destroy,
        ).pack(side="right", padx=(8, 0))

        ctk.CTkButton(
            footer,
            text="Применить",
            width=130,
            height=36,
            command=self._confirm,
        ).pack(side="right")

        self._update_count()

    def _apply_filter(self) -> None:
        query = self._search_var.get().strip().lower()
        for entry, row in self._rows:
            if not query or query in entry.title.lower():
                row.pack(fill="x", pady=3)
            else:
                row.pack_forget()

    def _select_all(self) -> None:
        query = self._search_var.get().strip().lower()
        for entry, _ in self._rows:
            if not query or query in entry.title.lower():
                self._vars[entry.index].set(True)

    def _deselect_all(self) -> None:
        query = self._search_var.get().strip().lower()
        for entry, _ in self._rows:
            if not query or query in entry.title.lower():
                self._vars[entry.index].set(False)

    def _update_count(self) -> None:
        selected = sum(1 for v in self._vars.values() if v.get())
        self._count_label.configure(
            text=f"Выбрано: {selected} из {len(self._entries)}"
        )

    def _confirm(self) -> None:
        chosen = [idx for idx, var in self._vars.items() if var.get()]
        self._on_confirm(chosen)
        self.destroy()
