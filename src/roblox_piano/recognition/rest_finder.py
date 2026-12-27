#stellovate

from __future__ import annotations

from fractions import Fraction

from roblox_piano.recognition.dot_counter import DotCounter
from roblox_piano.recognition.geometry import Box, polygon_area
from roblox_piano.recognition.notation import Event
from roblox_piano.recognition.page_shapes import Shape
from roblox_piano.recognition.system_shapes import SystemShapes

REST_DURATIONS = {
    "restQuarter": Fraction(1),
    "rest8th": Fraction(1, 2),
    "rest16th": Fraction(1, 4),
    "rest32nd": Fraction(1, 8),
    "rest64th": Fraction(1, 16),
    "rest128th": Fraction(1, 32),
    "rest256th": Fraction(1, 64),
    "restDoubleWhole": Fraction(8),
    "restLonga": Fraction(16),
}
DISPLACED_REST_CONFIDENCE = 0.8
TREMOLO_BAR_GAP = 1.2


class RestFinder:
    def __init__(self, page: SystemShapes, dots: DotCounter) -> None:
        self._page = page
        self._space = page.space
        self._dots = dots

    def find(self) -> list[Event]:
        events: list[Event] = []
        for glyph in self._page.glyphs:
            duration = REST_DURATIONS.get(glyph.name)
            index = self._page.nearest_staff(glyph.box.center_y)
            margin = 1.5 if glyph.match.confidence < DISPLACED_REST_CONFIDENCE else 5.0
            is_near_staff = self._page.staff_containing(glyph.box.center_y, margin) is not None
            if duration is None or not is_near_staff or not self._page.is_own(glyph.box):
                continue
            if self._page.is_used(glyph.shape) or not self._page.is_inside_music(glyph.box):
                continue
            self._page.use(glyph.shape)
            factor = self._dots.factor_beside(self._rest_dot_anchor(glyph.box), glyph.box.x1)
            events.append(Event(glyph.box.x0, index, duration * factor))
        for shape in self._page.shapes:
            if self._is_tremolo_bar(shape.box):
                continue
            rest = self._block_rest(shape)
            if rest is not None:
                events.append(rest)
        return events

    def _rest_dot_anchor(self, box: Box) -> Box:
        y = box.y0 + min(box.height / 2, 0.6 * self._space)
        return Box(box.x0, y, box.x1, y)

    def _is_tremolo_bar(self, box: Box) -> bool:
        return any(
            abs(other.box.x0 - box.x0) + abs(other.box.x1 - box.x1) < 0.2 * self._space
            and abs(other.box.height - box.height) < 0.1 * self._space
            and 0 < abs(other.box.center_y - box.center_y) < TREMOLO_BAR_GAP * self._space
            for other in self._page.shapes
        )

    def _block_rest(self, shape: Shape) -> Event | None:
        box = shape.box
        if self._page.is_used(shape) or not 0.8 <= box.width / self._space <= 2:
            return None
        if not 0.32 <= box.height / self._space <= 0.68:
            return None
        if polygon_area(shape.contours[0]) < 0.8 * box.width * box.height:
            return None
        index = self._page.staff_containing(box.center_y)
        if index is None and self._rests_on_ledger(box):
            index = self._page.nearest_staff(box.center_y)
        if index is None or not self._page.is_inside_music(box):
            return None
        staff = self._page.system.staves[index]
        lines_down = (box.center_y - staff.top) / staff.space
        hangs = lines_down - round(lines_down) > 0
        self._page.use(shape)
        factor = self._dots.factor_beside(box, box.x1)
        if hangs:
            return Event(box.x0, index, Fraction(4) * factor, fills_measure=factor == 1)
        return Event(box.x0, index, Fraction(2) * factor)

    def _rests_on_ledger(self, box: Box) -> bool:
        return self._page.is_own(box) and any(
            line.x0 < box.x0
            and line.x1 > box.x1
            and min(abs(line.center_y - box.y0), abs(line.center_y - box.y1)) < 0.15 * self._space
            for line in self._page.lines.horizontal
        )
