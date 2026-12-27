#stellovate

from __future__ import annotations

import tkinter as tk
from collections.abc import Collection

from roblox_piano.gui.theme import Theme

HEIGHT = 40
BLACK_KEY_HEIGHT = 24
BLACK_KEY_WIDTH = 0.6
LOWEST_PITCH = 21
HIGHEST_PITCH = 108
WHITE_STEPS = frozenset({0, 2, 4, 5, 7, 9, 11})


class PianoKeys:
    """An 88-key piano that lights up the keys being pressed."""

    def __init__(self, parent: tk.Misc, theme: Theme) -> None:
        self._theme = theme
        self._keys: dict[int, int] = {}
        self._lit: frozenset[int] = frozenset()
        self.canvas = tk.Canvas(
            parent,
            width=1,
            height=theme.px(HEIGHT),
            background=theme.background,
            highlightthickness=0,
        )
        self.canvas.bind("<Configure>", lambda _: self._draw())

    def light(self, pitches: Collection[int]) -> None:
        wanted = frozenset(pitches)
        for pitch in wanted ^ self._lit:
            if pitch in self._keys:
                color = self._theme.accent if pitch in wanted else self._resting_color(pitch)
                self.canvas.itemconfigure(self._keys[pitch], fill=color)
        self._lit = wanted

    def _draw(self) -> None:
        self.canvas.delete("all")
        self._keys = {}
        theme = self._theme
        pitches = range(LOWEST_PITCH, HIGHEST_PITCH + 1)
        whites = [pitch for pitch in pitches if _is_white(pitch)]
        step = self.canvas.winfo_width() / len(whites)
        lefts = {pitch: round(index * step) for index, pitch in enumerate(whites)}
        for index, pitch in enumerate(whites):
            right = round((index + 1) * step) - theme.px(1)
            self._add_key(pitch, lefts[pitch], right, theme.px(HEIGHT))
        half_width = step * BLACK_KEY_WIDTH / 2
        for pitch in pitches:
            if not _is_white(pitch):
                middle = lefts[pitch + 1]
                left, right = round(middle - half_width), round(middle + half_width)
                self._add_key(pitch, left, right, theme.px(BLACK_KEY_HEIGHT))
        lit, self._lit = self._lit, frozenset()
        self.light(lit)

    def _add_key(self, pitch: int, left: int, right: int, height: int) -> None:
        self._keys[pitch] = self.canvas.create_rectangle(
            left,
            0,
            right,
            height,
            fill=self._resting_color(pitch),
            width=0,
        )

    def _resting_color(self, pitch: int) -> str:
        return self._theme.white_key if _is_white(pitch) else self._theme.black_key


def _is_white(pitch: int) -> bool:
    return pitch % 12 in WHITE_STEPS
