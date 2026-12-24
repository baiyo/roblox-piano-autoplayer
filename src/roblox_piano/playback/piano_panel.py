#stellovate

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from roblox_piano.playback.interfaces import KeySender, PianoControl

FULL_LOUDNESS = 112
VOLUME_STEP_PERCENT = 10
LOWEST_VOLUME_PERCENT = 20
FULL_VOLUME_PERCENT = 100
TRANSPOSE_LIMIT = 12


class LoudnessMode(Enum):
    VOLUME = "Volume keys"
    VELOCITY = "Velocity keys"
    OFF = "Off"


@dataclass
class PianoState:
    volume_percent: int = FULL_VOLUME_PERCENT
    transposition: int = 0
    wanted_transposition: int = 0

    def shift_transposition(self, semitones: int) -> None:
        shifted = self.wanted_transposition + semitones
        self.wanted_transposition = max(-TRANSPOSE_LIMIT, min(TRANSPOSE_LIMIT, shifted))


class PianoPanel:
    def __init__(self, sender: KeySender, state: PianoState, mode: LoudnessMode) -> None:
        self._sender = sender
        self._state = state
        self._mode = mode
        self._velocity: int | None = None

    def shift_transposition(self, semitones: int) -> int:
        self._state.shift_transposition(semitones)
        return self._state.wanted_transposition

    def apply_transposition(self) -> None:
        change = self._state.wanted_transposition - self._state.transposition
        if change == 0:
            return
        control = PianoControl.TRANSPOSE_UP if change > 0 else PianoControl.TRANSPOSE_DOWN
        self._sender.tap_control(control, abs(change))
        self._state.transposition += change

    def set_loudness(self, loudness: int) -> None:
        if self._mode is LoudnessMode.VOLUME:
            self._set_volume(loudness)
        elif self._mode is LoudnessMode.VELOCITY and loudness != self._velocity:
            self._sender.set_velocity(loudness)
            self._velocity = loudness

    def _set_volume(self, loudness: int) -> None:
        steps = round(loudness * FULL_VOLUME_PERCENT / FULL_LOUDNESS / VOLUME_STEP_PERCENT)
        percent = steps * VOLUME_STEP_PERCENT
        percent = max(LOWEST_VOLUME_PERCENT, min(FULL_VOLUME_PERCENT, percent))
        change = (percent - self._state.volume_percent) // VOLUME_STEP_PERCENT
        if change == 0:
            return
        control = PianoControl.VOLUME_UP if change > 0 else PianoControl.VOLUME_DOWN
        self._sender.tap_control(control, abs(change))
        self._state.volume_percent = percent
