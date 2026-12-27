#stellovate

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from roblox_piano.gui.disclosure import Disclosure
from roblox_piano.gui.fitted_text import FittedLabel
from roblox_piano.gui.theme import Theme
from roblox_piano.gui.widget_styles import CHOICE, SMALL_BUTTON
from roblox_piano.playback.piano_buttons import ButtonMethod
from roblox_piano.playback.piano_panel import LoudnessMode

EXPLANATIONS = {
    LoudnessMode.VOLUME.value: "Clicks the piano's volume arrows for loud and soft parts",
    LoudnessMode.VELOCITY.value: "Plays louder or softer with Alt. Only some pianos have this",
    LoudnessMode.OFF.value: "Plays every note at the same loudness",
    ButtonMethod.MOUSE.value: "Clicks the arrows for you. If it misses, set the button spots",
    ButtonMethod.ARROW_KEYS.value: "Presses the arrow keys on your keyboard instead",
}


class PianoSettingsPanel:
    """How the player works the piano itself. Most people set this once."""

    def __init__(
        self,
        parent: tk.Misc,
        theme: Theme,
        on_set_spots: Callable[[], None],
        on_open: Callable[[], None],
    ) -> None:
        self._theme = theme
        self.loudness = tk.StringVar(parent, value=LoudnessMode.VOLUME.value)
        self.button_method = tk.StringVar(parent, value=ButtonMethod.MOUSE.value)
        self._section = Disclosure(parent, theme, "Piano settings", on_open)
        self.frame = self._section.frame
        self.fold = self._section.fold
        body = self._section.body
        body.columnconfigure(1, weight=1)
        self._add_choices(0, "Loudness", self.loudness, [mode.value for mode in LoudnessMode])
        self._add_choices(
            2,
            "Piano buttons",
            self.button_method,
            [method.value for method in ButtonMethod],
        )
        self._spots_button = ttk.Button(body, style=SMALL_BUTTON, command=on_set_spots)
        self._spots_button.grid(row=2, column=1, sticky="e")
        self.show_setting_spots(False)
        self.button_method.trace_add("write", lambda *_: self._enable_spots())

    def show_setting_spots(self, is_setting: bool) -> None:
        self._spots_button.configure(text="Cancel" if is_setting else "Set button spots")

    def _enable_spots(self) -> None:
        uses_mouse = self.button_method.get() == ButtonMethod.MOUSE.value
        self._spots_button.state(["!disabled" if uses_mouse else "disabled"])

    def _add_choices(self, row: int, name: str, value: tk.StringVar, choices: list[str]) -> None:
        theme, body = self._theme, self._section.body
        tk.Label(
            body,
            text=name,
            font=theme.small_font,
            foreground=theme.muted_text,
            background=theme.background,
            borderwidth=0,
            padx=0,
        ).grid(row=row, column=0, sticky="w", padx=(0, theme.px(12)))
        explanation = FittedLabel(body, theme, theme.small_font, theme.muted_text)
        explanation.grid(row=row + 1, column=0, columnspan=2, sticky="ew", pady=(0, theme.px(8)))
        explanation.show(EXPLANATIONS[value.get()])
        value.trace_add("write", lambda *_: explanation.show(EXPLANATIONS[value.get()]))
        options = tk.Frame(body, background=theme.background)
        options.grid(row=row, column=1, sticky="w", pady=theme.px(2))
        for choice in choices:
            ttk.Radiobutton(
                options,
                text=choice,
                value=choice,
                variable=value,
                style=CHOICE,
            ).pack(side="left")
