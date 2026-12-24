#stellovate

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from roblox_piano.gui.theme import Theme

BAR_HEIGHT = 12


def format_time(seconds: float) -> str:
    minutes, remainder = divmod(int(seconds), 60)
    return f"{minutes}:{remainder:02d}"


class Timeline:
    def __init__(self, parent: tk.Misc, theme: Theme, on_seek: Callable[[float], None]) -> None:
        self._on_seek = on_seek
        self._duration = 0.0
        self._time_text = tk.StringVar(parent, value="0:00 / 0:00")
        self.frame = tk.Frame(parent, background=theme.background)
        tk.Label(
            self.frame,
            textvariable=self._time_text,
            font=theme.small_font,
            foreground=theme.text,
            background=theme.background,
        ).pack(anchor="e")
        self._bar = tk.Canvas(
            self.frame,
            height=BAR_HEIGHT,
            background=theme.selected,
            highlightthickness=0,
            cursor="hand2",
        )
        self._bar.pack(fill="x")
        self._played = self._bar.create_rectangle(0, 0, 0, BAR_HEIGHT, fill=theme.accent, width=0)
        self._bar.bind("<Button-1>", self._seek_to_click)

    def set_duration(self, seconds: float) -> None:
        self._duration = seconds
        self.show_position(0.0)

    def show_position(self, seconds: float) -> None:
        ratio = seconds / self._duration if self._duration else 0.0
        self._bar.coords(self._played, 0, 0, ratio * self._bar.winfo_width(), BAR_HEIGHT)
        self._time_text.set(f"{format_time(seconds)} / {format_time(self._duration)}")

    def _seek_to_click(self, event: tk.Event[tk.Canvas]) -> None:
        if self._duration:
            ratio = max(0.0, min(1.0, event.x / self._bar.winfo_width()))
            self._on_seek(ratio * self._duration)
