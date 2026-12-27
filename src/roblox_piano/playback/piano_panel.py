#stellovate

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from roblox_piano.playback.interfaces import KeySender, PianoButton, PianoButtons

FULL_LOUDNESS = 112
VOLUME_STEP_PERCENT = 20
LOWEST_VOLUME_PERCENT = 40
FULL_VOLUME_PERCENT = 140
TRANSPOSE_LIMIT = 12
BUTTON_PRESS_SECONDS = 0.03


class LoudnessMode(Enum):
    VOLUME = "Volume buttons"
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


def volume_for(loudness: int) -> int:
    steps = round(loudness * FULL_VOLUME_PERCENT / FULL_LOUDNESS / VOLUME_STEP_PERCENT)
    return max(LOWEST_VOLUME_PERCENT, min(FULL_VOLUME_PERCENT, steps * VOLUME_STEP_PERCENT))


class PianoPanel:
    def __init__(
        self,
        sender: KeySender,
        buttons: PianoButtons,
        state: PianoState,
        mode: LoudnessMode,
    ) -> None:
        self._sender = sender
        self._buttons = buttons
        self._state = state
        self._mode = mode
        self._velocity: int | None = None
        self.is_blocked = False

    def shift_transposition(self, semitones: int) -> int:
        self._state.shift_transposition(semitones)
        return self._state.wanted_transposition

    def apply_transposition(self) -> None:
        while self._state.transposition != self._state.wanted_transposition:
            is_up = self._state.transposition < self._state.wanted_transposition
            if not self._press(PianoButton.TRANSPOSE_UP if is_up else PianoButton.TRANSPOSE_DOWN):
                return
            self._state.transposition += 1 if is_up else -1

    def reset_volume(self) -> None:
        if self._mode is not LoudnessMode.VOLUME:
            return
        for _ in range(FULL_VOLUME_PERCENT // VOLUME_STEP_PERCENT):
            if not self._press(PianoButton.VOLUME_DOWN):
                return
            self._state.volume_percent = max(0, self._state.volume_percent - VOLUME_STEP_PERCENT)

    def prepare_loudness(self, loudness: int, available_seconds: float) -> None:
        uses_volume = self._mode is LoudnessMode.VOLUME
        target = volume_for(loudness) if uses_volume else FULL_VOLUME_PERCENT
        remaining = available_seconds
        while self._state.volume_percent != target and remaining >= BUTTON_PRESS_SECONDS:
            is_up = self._state.volume_percent < target
            if not self._press(PianoButton.VOLUME_UP if is_up else PianoButton.VOLUME_DOWN):
                return
            self._state.volume_percent += VOLUME_STEP_PERCENT if is_up else -VOLUME_STEP_PERCENT
            remaining -= BUTTON_PRESS_SECONDS
            if self._state.volume_percent == FULL_VOLUME_PERCENT and remaining >= BUTTON_PRESS_SECONDS:
                self._press(PianoButton.VOLUME_UP)

    def _press(self, button: PianoButton) -> bool:
        was_pressed = self._buttons.press(button)
        self.is_blocked = not was_pressed
        return was_pressed

    def strike_with(self, loudness: int) -> None:
        if self._mode is LoudnessMode.VELOCITY and loudness != self._velocity:
            self._sender.set_velocity(loudness)
            self._velocity = loudness
