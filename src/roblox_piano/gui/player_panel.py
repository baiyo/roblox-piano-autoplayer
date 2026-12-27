#stellovate

from __future__ import annotations

import time
import tkinter as tk
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import Enum
from tkinter import ttk

from roblox_piano.gui.disclosure import Disclosure
from roblox_piano.gui.fitted_text import FittedLabel
from roblox_piano.gui.piano_keys import PianoKeys
from roblox_piano.gui.sounding_notes import SoundingNotes
from roblox_piano.gui.theme import Theme
from roblox_piano.gui.timeline import Timeline
from roblox_piano.gui.widget_styles import BUTTON, KEYCAP, PRIMARY_BUTTON
from roblox_piano.playback.scheduler import Schedule

STATUS_LINES = 2
WARNING_LINES = 5
PIANO_NEEDS_WINDOW_HEIGHT = 740
PAUSE_CLICK_SECONDS = 0.3
SHORTCUTS = (
    ("F6", "Play/pause"),
    ("F7", "Start"),
    ("F8", "Close"),
    ("PgUp/PgDn", "Transpose"),
)


class Transport(Enum):
    STOPPED = "Play"
    WAITING = "Cancel"
    PLAYING = "Pause"


@dataclass(frozen=True)
class PlayerActions:
    play: Callable[[], None]
    pause: Callable[[], None]
    cancel: Callable[[], None]
    restart: Callable[[], None]
    seek: Callable[[float], None]
    open_warnings: Callable[[], None]


class PlayerPanel:
    def __init__(self, parent: tk.Misc, theme: Theme, actions: PlayerActions) -> None:
        self._theme = theme
        self._actions = actions
        self._transport = Transport.STOPPED
        self._last_playing_at = float("-inf")
        self._is_pause_click = False
        self._is_problem = False
        self.status = tk.StringVar(parent)
        self.frame = tk.Frame(parent, background=theme.background)
        self._title = FittedLabel(self.frame, theme, theme.title_font, theme.text)
        self._title.pack(fill="x")
        self._details = FittedLabel(self.frame, theme, theme.small_font, theme.muted_text)
        self._details.pack(fill="x", pady=(theme.px(4), theme.px(12)))
        self._timeline = Timeline(self.frame, theme, actions.seek)
        self._timeline.frame.pack(fill="x")
        self._piano_keys = PianoKeys(self.frame, theme)
        self._sounding_notes: SoundingNotes | None = None
        self._build_status()
        self._build_buttons()
        self._build_warnings()

    def _build_status(self) -> None:
        theme = self._theme
        row = tk.Frame(self.frame, background=theme.background)
        row.pack(fill="x", pady=(theme.px(12), theme.px(12)))
        self._dot = tk.Label(
            row,
            text="●",
            font=theme.small_font,
            background=theme.background,
            borderwidth=0,
            padx=0,
            pady=theme.px(2),
        )
        self._dot.pack(side="left", anchor="n", padx=(0, theme.px(8)))
        self._status_label = tk.Label(
            row,
            textvariable=self.status,
            font=theme.body_font,
            foreground=theme.text,
            background=theme.background,
            height=STATUS_LINES,
            width=1,
            anchor="nw",
            justify="left",
            borderwidth=0,
            padx=0,
            pady=0,
        )
        self._status_label.pack(side="left", fill="x", expand=True)
        self._status_label.bind(
            "<Configure>",
            lambda event: self._status_label.configure(wraplength=event.width),
        )
        self._color_status()

    def _build_buttons(self) -> None:
        row = tk.Frame(self.frame, background=self._theme.background)
        row.pack(fill="x")
        self._play_button = ttk.Button(
            row,
            text=self._transport.value,
            width=8,
            style=PRIMARY_BUTTON,
            command=self._press_play_button,
        )
        self._play_button.bind("<ButtonPress-1>", lambda _: self._remember_click())
        self._play_button.pack(side="left", padx=(0, self._theme.px(8)))
        self._restart_button = ttk.Button(
            row,
            text="Back to start",
            style=BUTTON,
            command=self._actions.restart,
        )
        self._restart_button.pack(side="left")
        self._play_button.state(["disabled"])
        self._restart_button.state(["disabled"])

    def _build_warnings(self) -> None:
        theme = self._theme
        self._warning_slot = tk.Frame(self.frame, background=theme.background, height=1)
        self._warning_slot.pack(fill="x")
        self._warnings = Disclosure(self._warning_slot, theme, "", self._actions.open_warnings)
        self.fold_warnings = self._warnings.fold
        self._warning_text = tk.Text(
            self._warnings.body,
            height=WARNING_LINES,
            width=1,
            wrap="word",
            font=theme.small_font,
            foreground=theme.text,
            background=theme.background,
            highlightthickness=0,
            borderwidth=0,
            spacing3=theme.px(4),
            state="disabled",
        )
        self._warning_text.pack(fill="x")

    def show_song(self, title: str, details: str, warnings: Sequence[str] = ()) -> None:
        self._title.show(title)
        self._details.show(details)
        self._warning_text.configure(state="normal")
        self._warning_text.replace("1.0", "end", "\n".join(warnings))
        self._warning_text.configure(state="disabled")
        if warnings:
            count = len(warnings)
            self._warnings.rename(f"{count} thing{'s' if count > 1 else ''} to check in this sheet")
            self._warnings.frame.pack(fill="x", pady=(self._theme.px(8), 0))
        else:
            self._warnings.frame.pack_forget()
            self._warning_slot.configure(height=1)

    def fit_window(self, height: int) -> None:
        """Leave the piano out of short windows, so the song list keeps its room."""
        canvas = self._piano_keys.canvas
        if height < self._theme.px(PIANO_NEEDS_WINDOW_HEIGHT):
            canvas.pack_forget()
        elif not canvas.winfo_manager():
            canvas.pack(after=self._timeline.frame, fill="x", pady=(self._theme.px(8), 0))

    def enable_play(self) -> None:
        self._play_button.state(["!disabled"])

    def show_schedule(self, schedule: Schedule | None) -> None:
        self._timeline.show_song(schedule)
        self._sounding_notes = SoundingNotes(schedule) if schedule else None
        self._piano_keys.light(())
        self._restart_button.state(["!disabled" if schedule else "disabled"])

    def show_position(self, seconds: float, is_playing: bool) -> None:
        self._timeline.show_position(seconds)
        if self._sounding_notes is not None:
            pitches = self._sounding_notes.move_to(seconds)
            self._piano_keys.light(pitches if is_playing else ())

    def show_status(self, message: str, is_problem: bool = False) -> None:
        self.status.set(message)
        self._is_problem = is_problem
        self._color_status()

    def show_transport(self, transport: Transport) -> None:
        if transport is Transport.PLAYING:
            self._last_playing_at = time.monotonic()
        if transport is not self._transport:
            self._transport = transport
            self._play_button.configure(text=transport.value)
            self._color_status()

    def _color_status(self) -> None:
        theme = self._theme
        color = theme.unplayed
        if self._transport is not Transport.STOPPED:
            color = theme.accent
        if self._is_problem:
            color = theme.warning
        self._dot.configure(foreground=color)

    def _remember_click(self) -> None:
        """Clicking here takes focus from Roblox, which pauses the song before the click lands."""
        self._is_pause_click = time.monotonic() - self._last_playing_at < PAUSE_CLICK_SECONDS

    def _press_play_button(self) -> None:
        is_pause_click, self._is_pause_click = self._is_pause_click, False
        if is_pause_click or self._transport is Transport.PLAYING:
            self._actions.pause()
        elif self._transport is Transport.WAITING:
            self._actions.cancel()
        else:
            self._actions.play()


def build_shortcut_row(parent: tk.Misc, theme: Theme) -> tk.Frame:
    row = tk.Frame(parent, background=theme.background)
    for index, (key, action) in enumerate(SHORTCUTS):
        ttk.Label(row, text=key, style=KEYCAP).pack(
            side="left",
            padx=(theme.px(12) if index else 0, 0),
        )
        tk.Label(
            row,
            text=action,
            font=theme.small_font,
            foreground=theme.muted_text,
            background=theme.background,
            borderwidth=0,
            padx=0,
        ).pack(side="left", padx=(theme.px(4), 0))
    return row
