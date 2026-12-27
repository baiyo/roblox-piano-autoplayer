#stellovate

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from roblox_piano.gui.chevron_image import chevron_image
from roblox_piano.gui.theme import Theme
from roblox_piano.gui.widget_styles import QUIET_BUTTON


class Disclosure:
    """A section that stays folded away until its heading is pressed."""

    def __init__(
        self,
        parent: tk.Misc,
        theme: Theme,
        heading: str,
        on_open: Callable[[], None],
    ) -> None:
        self._on_open = on_open
        self._theme = theme
        self._heading = heading
        self._is_open = False
        self.frame = tk.Frame(parent, background=theme.background)
        self._button = ttk.Button(self.frame, style=QUIET_BUTTON, command=self._toggle)
        self._button.configure(compound="left")
        self._chevrons = {
            is_open: chevron_image(parent, theme, is_open) for is_open in (False, True)
        }
        self._button.pack(anchor="w")
        self.body = tk.Frame(self.frame, background=theme.background)
        self._show_heading()

    def rename(self, heading: str) -> None:
        self._heading = heading
        self._show_heading()

    def fold(self) -> None:
        if self._is_open:
            self._toggle()

    def _toggle(self) -> None:
        self._is_open = not self._is_open
        if self._is_open:
            self._on_open()
            self.body.pack(fill="x", padx=(self._theme.px(12), 0), pady=(self._theme.px(4), 0))
        else:
            self.body.pack_forget()
        self._show_heading()

    def _show_heading(self) -> None:
        self._button.configure(text=self._heading, image=self._chevrons[self._is_open])
