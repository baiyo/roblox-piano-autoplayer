#stellovate

from __future__ import annotations

from collections.abc import Sequence

from roblox_piano.recognition.expression_area import ExpressionArea, is_letter
from roblox_piano.recognition.geometry import Box, merge_boxes
from roblox_piano.recognition.page_shapes import Shape


class ArpeggioFinder:
    def __init__(self, area: ExpressionArea) -> None:
        self._area = area
        self._space = area.space

    def find(self) -> None:
        waves = sorted(
            (
                shape
                for shape in self._area.shapes
                if shape.is_curved
                and not self._area.is_used(shape)
                and not is_letter(shape)
                and 0.3 * self._space < shape.box.width < 1.1 * self._space
                and shape.box.height > 0.8 * self._space
            ),
            key=lambda shape: (round(shape.box.x0 / (0.1 * self._space)), shape.box.y0),
        )
        columns: list[list[Shape]] = []
        for shape in waves:
            last = columns[-1][-1] if columns else None
            if (
                last is not None
                and abs(last.box.x0 - shape.box.x0) < 0.15 * self._space
                and abs(last.box.height - shape.box.height) < 0.1 * self._space
                and shape.box.y0 - last.box.y1 < 0.15 * self._space
            ):
                columns[-1].append(shape)
            else:
                columns.append([shape])
        columns.sort(key=len, reverse=True)  # A long arrowhead can look like a short wave.
        for index, column in enumerate(columns):
            if self._area.is_used(column[0]):
                continue
            wave = merge_boxes([shape.box for shape in column])
            arrow = self._arrow_of(wave, column)
            box = merge_boxes([wave, arrow.box]) if arrow is not None else wave
            is_wave = len(column) > 1 or arrow is not None or self._turn_count(column[0]) > 5
            if not is_wave or box.height < 1.5 * self._space:
                continue
            members = [
                head
                for event in self._area.note_events
                for head in event.heads
                if -0.2 * self._space < head.box.x0 - box.x1 < 3 * self._space
                and box.y0 - self._space < head.box.center_y < box.y1 + self._space
            ]
            if not members:
                continue
            first_x = min(head.box.x0 for head in members)
            self._area.use(column if arrow is None else [*column, arrow])
            is_rolled_down = arrow is not None and arrow.box.center_y > wave.center_y
            for head in members:
                if head.box.x0 < first_x + 1.6 * self._space:
                    head.arpeggio = index
                    head.is_rolled_down = is_rolled_down

    def _arrow_of(self, wave: Box, column: Sequence[Shape]) -> Shape | None:
        """The arrowhead at one end of the wave tells in which direction the chord is rolled."""
        return next(
            (
                shape
                for shape in self._area.shapes
                if shape.is_curved
                and not self._area.is_used(shape)
                and not any(shape is member for member in column)
                and 1.3 * wave.width < shape.box.width < 2.5 * wave.width
                and 0.9 * self._space < shape.box.height < 2.6 * self._space
                and abs(shape.box.center_x - wave.center_x) < 0.15 * self._space
                and -0.6 * self._space
                < max(wave.y0 - shape.box.y1, shape.box.y0 - wave.y1)
                < 0.2 * self._space
            ),
            None,
        )

    def _turn_count(self, shape: Shape) -> int:
        xs = [point[0] for point in shape.contours[0]]
        steps = [after - before for before, after in zip(xs, xs[1:]) if after != before]
        return sum(1 for before, after in zip(steps, steps[1:]) if before * after < 0)
