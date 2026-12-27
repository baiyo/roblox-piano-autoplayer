#stellovate

from __future__ import annotations

import tkinter as tk
from tkinter.font import Font as TkFont

from roblox_piano.gui.theme import Font, Theme

ELLIPSIS = "…"


def fit_text(text: str, font: TkFont, width: int) -> str:
    if font.measure(text) <= width:
        return text
    fitting, too_long = 0, len(text)
    while too_long - fitting > 1:
        middle = (fitting + too_long) // 2
        if font.measure(text[:middle].rstrip() + ELLIPSIS) <= width:
            fitting = middle
        else:
            too_long = middle
    return text[:fitting].rstrip() + ELLIPSIS


class FittedLabel(tk.Label):
    def __init__(self, parent: tk.Misc, theme: Theme, font: Font, color: str) -> None:
        super().__init__(
            parent,
            font=font,
            foreground=color,
            background=theme.background,
            anchor="w",
            width=1,
            borderwidth=0,
            padx=0,
        )
        self._font = TkFont(parent, font=font)
        self._full_text = ""
        self.bind("<Configure>", lambda _: self._fit())

    def show(self, text: str) -> None:
        self._full_text = text
        self._fit()

    def _fit(self) -> None:
        self.configure(text=fit_text(self._full_text, self._font, self.winfo_width()))
