#stellovate

from __future__ import annotations

from collections.abc import Sequence

from roblox_piano.recognition.geometry import Box
from roblox_piano.recognition.notation import OctaveShift
from roblox_piano.recognition.system_shapes import SystemShapes


class OctaveShiftFinder:
    def __init__(self, page: SystemShapes) -> None:
        self._page = page
        self._space = page.space

    def find(self, digits: Sequence[tuple[Box, int]]) -> list[OctaveShift]:
        shifts: list[OctaveShift] = []
        for box, digit in digits:
            start = box.x0 if digit == 8 else self._fifteen_start(box, digits)
            line_end = self._dashed_line_end(box)
            if digit not in (5, 8) or start is None or line_end is None:
                continue
            end, line_y = line_end
            is_above = self._line_faces_down(box, end, line_y)
            index = self._shifted_staff(box, is_above)
            if index is None:
                continue
            if is_above is None:
                is_above = box.center_y < self._page.system.staves[index].top
            octaves = 1 if digit == 8 else 2
            shifts.append(OctaveShift(index, start, end, 12 * octaves * (1 if is_above else -1)))
        return shifts

    def _fifteen_start(self, five: Box, digits: Sequence[tuple[Box, int]]) -> float | None:
        return next(
            (
                box.x0
                for box, digit in digits
                if digit == 1
                and abs(box.center_y - five.center_y) < 0.3 * self._space
                and 0 < five.center_x - box.center_x < 1.5 * self._space
            ),
            None,
        )

    def _shifted_staff(self, digit: Box, is_above: bool | None) -> int | None:
        staves = self._page.system.staves
        if any(staff.top <= digit.center_y <= staff.bottom for staff in staves):
            return None
        if is_above is None:
            return self._page.nearest_staff(digit.center_y) if self._page.is_own(digit) else None
        if is_above:
            return next(
                (index for index, staff in enumerate(staves) if staff.top > digit.center_y),
                None,
            )
        above = [index for index, staff in enumerate(staves) if staff.bottom < digit.center_y]
        return above[-1] if above else None

    def _line_faces_down(self, digit: Box, end: float, line_y: float) -> bool | None:
        for line in self._page.lines.vertical:
            if abs(line.center_x - end) > 0.4 * self._space or line.height > 3 * self._space:
                continue
            if min(abs(line.y0 - line_y), abs(line.y1 - line_y)) < 0.4 * self._space:
                return line.center_y > line_y
        offset = (line_y - digit.center_y) / digit.height
        return offset < 0 if abs(offset) > 0.25 else None

    def _dashed_line_end(self, digit: Box) -> tuple[float, float] | None:
        dashes = sorted(
            (
                line
                for line in self._page.lines.horizontal
                if line.x0 > digit.center_x
                and digit.y0 - 0.5 * self._space <= line.center_y <= digit.y1 + 0.5 * self._space
            ),
            key=lambda line: line.x0,
        )
        end: float | None = None
        for dash in dashes:
            if abs(dash.center_y - dashes[0].center_y) > 0.2 * self._space:
                continue
            if dash.x0 - (end if end is not None else digit.x1 + 2.5 * self._space) > 2 * self._space:
                break
            end = max(end or 0.0, dash.x1)
        return (end, dashes[0].center_y) if end is not None else None
