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


class PianoControl(Enum):
    VOLUME_UP = auto()
    VOLUME_DOWN = auto()
    TRANSPOSE_UP = auto()
    TRANSPOSE_DOWN = auto()


class KeySender(Protocol):
    def press(self, strokes: Sequence[KeyStroke]) -> None: ...

    def release(self, strokes: Sequence[KeyStroke]) -> None: ...

    def release_all(self) -> None: ...

    def tap_control(self, control: PianoControl, count: int) -> None: ...

    def set_velocity(self, loudness: int) -> None: ...


class PlayerControls(Protocol):
    def poll_command(self) -> PlayerRequest | None: ...

    def is_target_focused(self) -> bool: ...


class Clock(Protocol):
    def now(self) -> float: ...

    def sleep(self, seconds: float) -> None: ...
