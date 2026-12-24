#stellovate

from __future__ import annotations

from collections.abc import Sequence

from roblox_piano.recognition.geometry import Box
from roblox_piano.recognition.notation import Barline, NoteHead, Volta
from roblox_piano.recognition.system_shapes import SystemShapes

OPENING_WIDTH = 22


class BarlineFinder:
    def __init__(self, page: SystemShapes) -> None:
        self._page = page
        self._space = page.space

    def find_barlines(self, heads: Sequence[NoteHead]) -> list[Barline]:
        tolerance = 0.35 * self._space
        staves = self._page.system.staves
        columns: list[float] = []
        candidates = [
            line
            for line in self._page.lines.vertical
            if line.height >= 3.3 * self._space
            and not any(self._page.touches(head.box, line) for head in heads)
        ]
        for line in sorted(candidates, key=lambda item: item.center_x):
            crosses_all = all(
                any(
                    abs(other.center_x - line.center_x) < 0.3 * self._space
                    and other.y0 <= staff.top + tolerance
                    and other.y1 >= staff.bottom - tolerance
                    for other in candidates
                )
                for staff in staves
            )
            fits = line.y0 >= staves[0].top - tolerance and line.y1 <= staves[-1].bottom + tolerance
            is_left_edge = line.center_x < staves[0].x0 + self._space
            if crosses_all and fits and not is_left_edge:
                columns.append(line.center_x)
        groups: list[list[float]] = []
        for x in columns:
            if groups and x - groups[-1][-1] < 1.2 * self._space:
                groups[-1].append(x)
            else:
                groups.append([x])
        repeats = self._repeat_dots()
        barlines = [
            Barline(
                group[-1],
                any(0 < group[0] - x < 1.5 * self._space for x in repeats),
                any(0 < x - group[-1] < 1.5 * self._space for x in repeats),
            )
            for group in groups
        ]
        right_edge = max(staff.x1 for staff in staves)
        if not barlines or barlines[-1].x < right_edge - 4 * self._space:
            has_music_after = any(
                head.box.x0 > (barlines[-1].x if barlines else staves[0].x0) for head in heads
            )
            if has_music_after:
                barlines.append(Barline(right_edge))
        return barlines

    def find_voltas(
        self,
        digits: Sequence[tuple[Box, int]],
        barlines: Sequence[Barline],
    ) -> list[Volta]:
        voltas: list[Volta] = []
        top = self._page.system.top
        opening = self._page.system.staves[0].x0 + OPENING_WIDTH * self._space
        for line in self._page.lines.horizontal:
            if not self._page.is_own(line) or line.width < 4 * self._space or not top - 12 * self._space < line.center_y < top:
                continue
            has_hook = any(
                abs(hook.center_x - line.x0) < 0.4 * self._space
                and abs(hook.y0 - line.center_y) < 0.4 * self._space
                for hook in self._page.lines.vertical
            )
            numbers = frozenset(
                digit
                for box, digit in digits
                if 0 < box.x0 - line.x0 < 5 * self._space
                and 0 < box.center_y - line.center_y < 3 * self._space
            )
            is_opening = line.x0 < opening
            starts_at_bar = is_opening or any(
                abs(bar.x - line.x0) < 3 * self._space for bar in barlines
            )
            if has_hook and numbers and starts_at_bar:
                voltas.append(Volta(line.x0, line.x1, numbers))
            elif is_opening and not has_hook and not numbers:
                voltas.append(Volta(line.x0, line.x1, frozenset()))
        return voltas

    def _repeat_dots(self) -> list[float]:
        dots = [glyph for glyph in self._page.glyphs if glyph.name == "augmentationDot"]
        columns: list[float] = []
        for staff in self._page.system.staves:
            upper_y = staff.top + 1.5 * staff.space
            lower_y = staff.top + 2.5 * staff.space
            for upper in dots:
                if abs(upper.box.center_y - upper_y) > 0.2 * staff.space:
                    continue
                for lower in dots:
                    is_pair = (
                        abs(lower.box.center_y - lower_y) < 0.2 * staff.space
                        and abs(lower.box.center_x - upper.box.center_x) < 0.1 * staff.space
                    )
                    near_bar = any(
                        abs(line.center_x - upper.box.center_x) < 1.6 * staff.space
                        and line.y0 <= staff.top + 0.35 * staff.space
                        and line.y1 >= staff.bottom - 0.35 * staff.space
                        for line in self._page.lines.vertical
                    )
                    if is_pair and near_bar:
                        self._page.use(upper.shape)
                        self._page.use(lower.shape)
                        columns.append(upper.box.center_x)
        return columns
