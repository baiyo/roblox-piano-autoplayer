#stellovate

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from roblox_piano.playback.key_map import KeyStroke, Modifier


DEFAULT_MODIFIER_GAP_SECONDS = 0.01


@dataclass(frozen=True)
class ScanCodeInput:
    scan_code: int
    is_down: bool
    is_extended: bool = False


def _consecutive_codes(keys: str, first_code: int) -> dict[str, int]:
    return {key: first_code + offset for offset, key in enumerate(keys)}


KEY_SCAN_CODES: dict[str, int] = {
    **_consecutive_codes("1234567890", 0x02),
    **_consecutive_codes("qwertyuiop", 0x10),
    **_consecutive_codes("asdfghjkl", 0x1E),
    **_consecutive_codes("zxcvbnm", 0x2C),
}
MODIFIER_SCAN_CODES: dict[Modifier, int] = {
    Modifier.SHIFT: 0x2A,
    Modifier.CTRL: 0x1D,
}
ALT_SCAN_CODE = 0x38
VELOCITY_KEYS = "1234567890qwertyuiopasdfghjklzxc"
LOUDNESS_LEVELS = 128
PRESS_ORDER: tuple[Modifier | None, ...] = (None, Modifier.SHIFT, Modifier.CTRL)


class ScanCodeSender:
    def __init__(
        self,
        send_inputs: Callable[[Sequence[ScanCodeInput]], None],
        sleep: Callable[[float], None],
        modifier_gap_seconds: float,
    ) -> None:
        self._send_inputs = send_inputs
        self._sleep = sleep
        self._modifier_gap_seconds = modifier_gap_seconds
        self._held_codes: set[int] = set()

    def press(self, strokes: Sequence[KeyStroke]) -> None:
        for modifier in PRESS_ORDER:
            codes = [
                KEY_SCAN_CODES[stroke.physical_key]
                for stroke in strokes
                if stroke.modifier is modifier
            ]
            if not codes:
                continue
            if modifier is None:
                self._set_keys(codes, is_down=True)
            else:
                self._press_with_modifier(codes, MODIFIER_SCAN_CODES[modifier])

    def release(self, strokes: Sequence[KeyStroke]) -> None:
        codes = [KEY_SCAN_CODES[stroke.physical_key] for stroke in strokes]
        self._set_keys([code for code in codes if code in self._held_codes], is_down=False)

    def release_all(self) -> None:
        self._set_keys(sorted(self._held_codes), is_down=False)

    def set_velocity(self, loudness: int) -> None:
        wanted = loudness * len(VELOCITY_KEYS) // LOUDNESS_LEVELS
        free_levels = [
            level
            for level, key in enumerate(VELOCITY_KEYS)
            if KEY_SCAN_CODES[key] not in self._held_codes
        ]
        level = min(free_levels, key=lambda candidate: abs(candidate - wanted), default=None)
        if level is None:
            return
        code = KEY_SCAN_CODES[VELOCITY_KEYS[level]]
        self._press_with_modifier([code], ALT_SCAN_CODE)
        self._set_keys([code], is_down=False)

    def _press_with_modifier(self, codes: list[int], modifier_code: int) -> None:
        self._set_keys([modifier_code], is_down=True)
        try:
            self._sleep(self._modifier_gap_seconds)
            self._set_keys(codes, is_down=True)
            self._sleep(self._modifier_gap_seconds)
        finally:
            self._set_keys([modifier_code], is_down=False)

    def _set_keys(self, codes: list[int], is_down: bool) -> None:
        if not codes:
            return
        if is_down:
            self._held_codes.update(codes)
        self._send_inputs([ScanCodeInput(code, is_down) for code in codes])
        if not is_down:
            self._held_codes.difference_update(codes)
