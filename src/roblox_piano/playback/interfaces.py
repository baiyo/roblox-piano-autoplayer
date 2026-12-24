#stellovate

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum, auto
from typing import Protocol

from roblox_piano.playback.key_map import KeyStroke


class PlayerCommand(Enum):
    TOGGLE_PAUSE = auto()
    STOP = auto()
    QUIT = auto()
    TRANSPOSE_UP = auto()
    TRANSPOSE_DOWN = auto()


@dataclass(frozen=True)
class SeekRequest:
    seconds: float


PlayerRequest = PlayerCommand | SeekRequest


class PianoButton(Enum):
    TRANSPOSE_UP = "Transpose up"
    TRANSPOSE_DOWN = "Transpose down"
    VOLUME_UP = "Volume up"
    VOLUME_DOWN = "Volume down"


class KeySender(Protocol):
    def press(self, strokes: Sequence[KeyStroke]) -> None: ...

    def release(self, strokes: Sequence[KeyStroke]) -> None: ...

    def release_all(self) -> None: ...

    def set_velocity(self, loudness: int) -> None: ...


class PianoButtons(Protocol):
    def press(self, button: PianoButton) -> bool: ...


class PlayerControls(Protocol):
    def poll_command(self) -> PlayerRequest | None: ...

    def is_target_focused(self) -> bool: ...


class Clock(Protocol):
    def now(self) -> float: ...

    def sleep(self, seconds: float) -> None: ...
