#stellovate

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from roblox_piano.gui.pitch_outline import pitch_outline
from roblox_piano.gui.theme import Theme
from roblox_piano.playback.scheduler import Schedule

HEIGHT = 56
COLUMN_WIDTH = 2
COLUMN_STEP = 3
MINIMUM_COLUMN_HEIGHT = 3


def format_time(seconds: float) -> str:
    minutes, remainder = divmod(int(seconds), 60)
    return f"{minutes}:{remainder:02d}"


class Timeline:
    """Draw the song as its range of notes over time, and report clicks as a share from 0 to 1."""

    def __init__(self, parent: tk.Misc, theme: Theme, on_seek: Callable[[float], None]) -> None:
        self._theme = theme
        self._on_seek = on_seek
        self._schedule: Schedule | None = None
        self._position = 0.0
        self._columns: list[int] = []
        self._played_count = 0
        self._pointer_x: int | None = None
        self._position_text = tk.StringVar(parent)
        self._duration_text = tk.StringVar(parent)
        self.frame = tk.Frame(parent, background=theme.background)
        self._bar = tk.Canvas(
            self.frame,
            width=1,
            height=theme.px(HEIGHT),
            background=theme.background,
            highlightthickness=0,
        )
        self._bar.pack(fill="x")
        times = tk.Frame(self.frame, background=theme.background)
        times.pack(fill="x", pady=(theme.px(4), 0))
        self._position_label = self._time_label(times, self._position_text)
        self._position_label.pack(side="left")
        self._time_label(times, self._duration_text).pack(side="right")
        self._bar.bind("<Configure>", lambda _: self._draw())
        self._bar.bind("<Button-1>", self._seek_to_click)
        self._bar.bind("<Motion>", lambda event: self._point_at(event.x))
        self._bar.bind("<Leave>", lambda _: self._point_at(None))
        self.show_song(None)

    def _time_label(self, parent: tk.Frame, text: tk.StringVar) -> tk.Label:
        return tk.Label(
            parent,
            textvariable=text,
            font=self._theme.small_font,
            foreground=self._theme.muted_text,
            background=self._theme.background,
            borderwidth=0,
            padx=0,
        )

    def show_song(self, schedule: Schedule | None) -> None:
        self._schedule = schedule
        self._position = 0.0
        self._duration_text.set(format_time(self._duration))
        self._bar.configure(cursor="hand2" if schedule else "")
        self._draw()
        self._show_time()

    def show_position(self, seconds: float) -> None:
        if seconds != self._position:
            self._position = seconds
            self._color_played()
            self._show_time()

    @property
    def _duration(self) -> float:
        return self._schedule.duration_seconds if self._schedule else 0.0

    def _draw(self) -> None:
        theme, height = self._theme, self._theme.px(HEIGHT)
        self._bar.delete("all")
        self._played_count = 0
        step = theme.px(COLUMN_STEP)
        count = max(1, self._bar.winfo_width() // step)
        outline = pitch_outline(self._schedule, count) if self._schedule else (None,) * count
        shortest = theme.px(MINIMUM_COLUMN_HEIGHT)
        self._columns = []
        for index, span in enumerate(outline):
            low, high = span or (0.0, 0.0)
            bottom = height - low * (height - shortest)
            top = height - shortest - high * (height - shortest)
            left = index * step
            self._columns.append(
                self._bar.create_rectangle(
                    left,
                    top if span else height - theme.px(1),
                    left + theme.px(COLUMN_WIDTH),
                    bottom,
                    fill=theme.unplayed,
                    width=0,
                )
            )
        self._color_played()

    def _color_played(self) -> None:
        ratio = self._position / self._duration if self._duration else 0.0
        played_count = round(ratio * len(self._columns))
        first, last = sorted((played_count, self._played_count))
        color = self._theme.accent if played_count > self._played_count else self._theme.unplayed
        for column in self._columns[first:last]:
            self._bar.itemconfigure(column, fill=color)
        self._played_count = played_count

    def _point_at(self, x: int | None) -> None:
        self._pointer_x = x
        self._show_time()

    def _show_time(self) -> None:
        if self._pointer_x is None or not self._duration:
            text = format_time(self._position)
        else:
            text = f"Jump to {format_time(self._share_at(self._pointer_x) * self._duration)}"
        self._position_text.set(text)

    def _share_at(self, x: int) -> float:
        return max(0.0, min(1.0, x / self._bar.winfo_width()))

    def _seek_to_click(self, event: tk.Event[tk.Canvas]) -> None:
        if self._duration:
            self._on_seek(self._share_at(event.x))
