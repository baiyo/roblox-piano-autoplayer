#stellovate

from __future__ import annotations

from collections.abc import Callable, Sequence
from enum import Enum

from roblox_piano.playback.button_spots import ButtonSpots, WindowSpot
from roblox_piano.playback.interfaces import PianoButton
from roblox_piano.playback.scan_code_sender import ScanCodeInput

ARROW_SCAN_CODES: dict[PianoButton, int] = {
    PianoButton.TRANSPOSE_UP: 0x48,
    PianoButton.TRANSPOSE_DOWN: 0x50,
    PianoButton.VOLUME_UP: 0x4D,
    PianoButton.VOLUME_DOWN: 0x4B,
}


class ButtonMethod(Enum):
    MOUSE = "Mouse clicks"
    ARROW_KEYS = "Arrow keys"


class MouseButtons:
    def __init__(self, click: Callable[[WindowSpot], bool], spots: ButtonSpots) -> None:
        self._click = click
        self._spots = spots

    def press(self, button: PianoButton) -> bool:
        return self._click(self._spots[button])


class ArrowKeyButtons:
    def __init__(self, send_inputs: Callable[[Sequence[ScanCodeInput]], None]) -> None:
        self._send_inputs = send_inputs

    def press(self, button: PianoButton) -> bool:
        code = ARROW_SCAN_CODES[button]
        self._send_inputs(
            [
                ScanCodeInput(code, is_down=True, is_extended=True),
                ScanCodeInput(code, is_down=False, is_extended=True),
            ]
        )
        return True
