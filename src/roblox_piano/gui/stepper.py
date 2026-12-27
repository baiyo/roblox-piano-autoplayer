#stellovate

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from roblox_piano.gui.theme import Theme
from roblox_piano.gui.widget_styles import SMALL_BUTTON

HOLD_MILLISECONDS = 400
REPEAT_MILLISECONDS = 70
VALUE_CHARACTERS = 5


class Stepper:
    """Minus and plus buttons around a value. Holding a button keeps stepping."""

    def __init__(
        self,
        parent: tk.Misc,
        theme: Theme,
        name: str,
        value: tk.StringVar,
        on_step: Callable[[int], None],
    ) -> None:
        self._on_step = on_step
        self._timer: str | None = None
        self.frame = tk.Frame(parent, background=theme.background)
        name_label = self._label(theme, theme.muted_text)
        name_label.configure(text=name)
        name_label.pack(side="left", padx=(0, theme.px(8)))
        self._button("−", -1).pack(side="left")
        value_label = self._label(theme, theme.text)
        value_label.configure(textvariable=value, width=VALUE_CHARACTERS)
        value_label.pack(side="left")
        self._button("+", 1).pack(side="left")

    def _label(self, theme: Theme, color: str) -> tk.Label:
        return tk.Label(
            self.frame,
            font=theme.small_font,
            foreground=color,
            background=theme.background,
            borderwidth=0,
            padx=0,
        )

    def _button(self, text: str, direction: int) -> ttk.Button:
        button = ttk.Button(self.frame, text=text, width=2, style=SMALL_BUTTON)
        button.bind("<ButtonPress-1>", lambda _: self._start(direction))
        button.bind("<ButtonRelease-1>", lambda _: self._stop())
        button.bind("<Leave>", lambda _: self._stop(), add=True)
        button.bind("<space>", lambda _: self._on_step(direction))
        return button

    def _start(self, direction: int) -> None:
        self._stop()
        self._on_step(direction)
        self._timer = self.frame.after(HOLD_MILLISECONDS, self._repeat, direction)

    def _repeat(self, direction: int) -> None:
        self._on_step(direction)
        self._timer = self.frame.after(REPEAT_MILLISECONDS, self._repeat, direction)

    def _stop(self) -> None:
        if self._timer is not None:
            self.frame.after_cancel(self._timer)
            self._timer = None
