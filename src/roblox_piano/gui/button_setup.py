#stellovate

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from roblox_piano.playback.button_spots import ButtonSpots
from roblox_piano.playback.interfaces import PianoButton, PlayerCommand
from roblox_piano.playback.windows_desktop import WindowsDesktop

POLL_MILLISECONDS = 20


class ButtonSetup:
    def __init__(
        self,
        root: tk.Tk,
        report: Callable[[str], None],
        on_finished: Callable[[ButtonSpots], None],
    ) -> None:
        self._root = root
        self._report = report
        self._on_finished = on_finished
        self._desktop = WindowsDesktop(allow_any_window=False)
        self._remaining = list(PianoButton)
        self._spots: ButtonSpots = {}
        self._is_cancelled = False

    def start(self) -> None:
        self._ask_for_next()
        self._poll()

    def cancel(self) -> None:
        self._is_cancelled = True

    def _ask_for_next(self) -> None:
        self._report(
            f"{len(self._spots) + 1} of {len(PianoButton)}: click Roblox, point at "
            f"{self._remaining[0].value.lower()} on the piano, then press F6."
        )

    def _poll(self) -> None:
        if self._is_cancelled:
            return
        if self._desktop.poll_command() is PlayerCommand.TOGGLE_PAUSE:
            self._record_spot()
        if self._remaining:
            self._root.after(POLL_MILLISECONDS, self._poll)
        else:
            self._on_finished(self._spots)

    def _record_spot(self) -> None:
        if not self._desktop.is_target_focused():
            self._report("Click Roblox first, then point at the button and press F6.")
            return
        with self._desktop:
            spot = self._desktop.pointed_window_spot()
        if spot is None:
            return
        self._spots[self._remaining.pop(0)] = spot
        if self._remaining:
            self._ask_for_next()
