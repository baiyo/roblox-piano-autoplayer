#stellovate

from __future__ import annotations

from collections.abc import Sequence
from enum import Enum, auto
from typing import Protocol

from roblox_piano.playback.key_map import KeyStroke


class PlayerCommand(Enum):
    TOGGLE_PAUSE = auto()
    STOP = auto()
    QUIT = auto()


class KeySender(Protocol):
    def press(self, strokes: Sequence[KeyStroke]) -> None: ...

    def release(self, strokes: Sequence[KeyStroke]) -> None: ...

    def release_all(self) -> None: ...


class PlayerControls(Protocol):
    def poll_command(self) -> PlayerCommand | None: ...

    def is_target_focused(self) -> bool: ...


class Clock(Protocol):
    def now(self) -> float: ...

    def sleep(self, seconds: float) -> None: ...
