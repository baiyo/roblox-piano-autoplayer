#stellovate

from __future__ import annotations

from collections.abc import Sequence
from itertools import pairwise

from roblox_piano.recognition.geometry import Box, merge_boxes
from roblox_piano.recognition.loose_digits import join_digits
from roblox_piano.recognition.notation import BarRepeat, LongRest, SystemNotation
from roblox_piano.recognition.system_shapes import SystemShapes

SLASH_NAME = "repeat1Bar"
SLASH_GAP = 1.6
DOT_REACH = 1.5
BARS_BY_SLASHES = {1: 1, 2: 2, 4: 4}
LONG_REST_LENGTHS = (8, 16)
NUMBER_REACH = 5.0
THICK_LINE = 0.3
MOST_RESTING_BARS = 200


class BarSignFinder:
    """Find the signs that stand for whole bars: simile signs and rests of many bars."""

    def __init__(self, page: SystemShapes, notation: SystemNotation) -> None:
        self._page = page
        self._space = page.space
        self._notation = notation
        edges = [notation.x0, *(barline.x for barline in notation.barlines)]
        self._bars = list(pairwise(edges))

    def find_bar_repeats(self) -> list[BarRepeat]:
        repeats: list[BarRepeat] = []
        for index, staff in enumerate(self._page.system.staves):
            middle = (staff.top + staff.bottom) / 2
            slashes = sorted(
                (
                    glyph
                    for glyph in self._page.glyphs
                    if glyph.name == SLASH_NAME
                    and abs(glyph.box.center_y - middle) < 0.6 * self._space
                ),
                key=lambda glyph: glyph.box.x0,
            )
            groups: list[list[Box]] = []
            for slash in slashes:
                if groups and slash.box.x0 - groups[-1][-1].x0 < SLASH_GAP * self._space:
                    groups[-1].append(slash.box)
                else:
                    groups.append([slash.box])
            for group in groups:
                sign = merge_boxes(group)
                distance = BARS_BY_SLASHES.get(len(group))
                if distance is not None and self._has_dots(sign):
                    repeats.extend(
                        BarRepeat(x, index, distance) for x in self._covered_bars(sign, distance)
                    )
        return repeats

    def find_long_rests(self, digits: Sequence[tuple[Box, int]]) -> list[LongRest]:
        """A number over a thick line, or over old-style long rests, counts silent bars."""
        top = self._page.system.top
        numbers = [
            (box, number)
            for box, number in join_digits(digits, self._space)
            if top - NUMBER_REACH * self._space < box.center_y < top
        ]
        found: list[LongRest] = []
        for left, right in self._bars:
            events = [event for event in self._notation.events if left <= event.x < right]
            if any(event.heads for event in events):
                continue
            has_long_rest = any(event.duration in LONG_REST_LENGTHS for event in events)
            if not has_long_rest and not self._has_thick_line(left, right):
                continue
            middle = (left + right) / 2
            inside = [item for item in numbers if left < item[0].center_x < right]
            box, bars = min(
                inside, key=lambda item: abs(item[0].center_x - middle), default=(None, 0)
            )
            if box is not None and 1 < bars <= MOST_RESTING_BARS:
                found.append(LongRest(middle, bars))
        return found

    def _has_dots(self, sign: Box) -> bool:
        dots = [glyph.box for glyph in self._page.glyphs if glyph.name == "augmentationDot"]
        reach = DOT_REACH * self._space
        near = [dot for dot in dots if sign.y0 < dot.center_y < sign.y1]
        return any(sign.x0 - reach < dot.center_x < sign.center_x for dot in near) and any(
            sign.center_x < dot.center_x < sign.x1 + reach for dot in near
        )

    def _covered_bars(self, sign: Box, count: int) -> list[float]:
        """A sign for one bar stands inside it. A longer one stands on the middle barline."""
        middles = [(left + right) / 2 for left, right in self._bars]
        if count == 1:
            return [
                middle
                for middle, (left, right) in zip(middles, self._bars)
                if left < sign.center_x < right
            ]
        barlines = [right for _, right in self._bars[:-1]]
        if not barlines:
            return []
        nearest = min(range(len(barlines)), key=lambda i: abs(barlines[i] - sign.center_x)) + 1
        return middles[max(nearest - count // 2, 0) : nearest + count // 2]

    def _has_thick_line(self, left: float, right: float) -> bool:
        lines = [
            segment.box
            for segment in self._page.segments
            if segment.thickness > THICK_LINE * self._space and segment.box.height < 0.1 * self._space
        ]
        blocks = [
            shape.box
            for shape in self._page.shapes
            if 0.3 * self._space < shape.box.height < 2.3 * self._space
        ]
        return any(
            box.width > 2.5 * self._space
            and left < box.x0
            and box.x1 < right
            and self._page.staff_containing(box.center_y, -1.5) is not None
            and box.width > 0.35 * (right - left)
            for box in (*lines, *blocks)
        )
