#stellovate

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from roblox_piano.gui.theme import Theme
from roblox_piano.gui.widget_styles import SEARCH


class SearchBox:
    def __init__(
        self,
        parent: tk.Misc,
        theme: Theme,
        text: tk.StringVar,
        on_leave: Callable[[], None],
    ) -> None:
        self._text = text
        self._left = theme.px(12)
        self.entry = ttk.Entry(parent, textvariable=text, font=theme.body_font, style=SEARCH)
        self._hint = tk.Label(
            self.entry,
            text="Search",
            font=theme.body_font,
            foreground=theme.muted_text,
            background=theme.surface,
            cursor="xterm",
            borderwidth=0,
            padx=0,
            pady=0,
        )
        self._hint.bind("<Button-1>", lambda _: self.entry.focus_set())
        self.entry.bind("<Escape>", lambda _: text.set(""))
        self.entry.bind("<Down>", lambda _: on_leave())
        self.entry.bind("<Return>", lambda _: on_leave())
        text.trace_add("write", lambda *_: self._show_hint())
        self._show_hint()

    def _show_hint(self) -> None:
        if self._text.get():
            self._hint.place_forget()
        else:
            self._hint.place(x=self._left, rely=0.5, anchor="w")
