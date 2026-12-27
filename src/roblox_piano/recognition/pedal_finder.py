#stellovate

from __future__ import annotations

from collections.abc import Sequence

from roblox_piano.recognition.expression_area import ExpressionArea, Line
from roblox_piano.recognition.geometry import Point
from roblox_piano.recognition.notation import MarkKind


class PedalFinder:
    def __init__(self, area: ExpressionArea) -> None:
        self._area = area
        self._space = area.space

    def find_signs(self) -> None:
        for sign in self._area.named_shapes():
            name, shape = sign.name, sign.shape
            if name not in ("pedalMark", "pedalUp") or shape.box.center_y < self._area.staves[-1].bottom:
                continue
            self._area.use([shape])
            if name == "pedalMark":
                self._area.add_mark(shape.box.x0, MarkKind.PEDAL_DOWN)
            else:
                self._area.add_mark(self._area.x_after(shape.box.x0), MarkKind.PEDAL_UP)

    def find_lines(self) -> None:
        floor = self._area.staves[-1].bottom + 1.5 * self._space
        level = [
            line
            for line in self._area.lines
            if abs(line.rise) < 0.05 * self._space
            and line.width > self._space
            and line.left[1] > floor
        ]
        rows: list[list[Line]] = []
        for line in sorted(level, key=lambda item: item.left):
            row = next(
                (row for row in rows if abs(row[-1].right[1] - line.left[1]) < 0.1 * self._space),
                None,
            )
            if row is None:
                rows.append([line])
            else:
                row.append(line)
        for row in rows:
            self._add_pedal_row(row)

    def _add_pedal_row(self, row: Sequence[Line]) -> None:
        first_x = min(event.x for event in self._area.notation.events)
        spans: list[list[Line]] = []
        for line in row:
            if spans and self._is_notch(spans[-1][-1], line):
                spans[-1].append(line)
            else:
                spans.append([line])
        for span in spans:
            left, right = span[0].left, span[-1].right
            starts_here = self._has_hook(left)
            ends_here = self._has_hook(right)
            is_carried_in = left[0] < first_x and not starts_here
            is_carried_out = right[0] > self._area.notation.x1 - 2 * self._space and not ends_here
            if not (starts_here or is_carried_in or len(span) > 1) or not (
                ends_here or is_carried_out or len(span) > 1
            ):
                continue
            self._area.add_mark(left[0], MarkKind.PEDAL_DOWN)
            for before, after in zip(span, span[1:]):
                notch = (before.right[0] + after.left[0]) / 2
                event = self._area.nearest_event(notch, self._area.notation.events)
                self._area.add_mark(self._area.x_at_event(event), MarkKind.PEDAL_UP)
                self._area.add_mark(self._area.x_at_event(event), MarkKind.PEDAL_DOWN)
            end = MarkKind.PEDAL_CONTINUES if is_carried_out else MarkKind.PEDAL_UP
            self._area.add_mark(self._area.x_after(right[0]), end)

    def _is_notch(self, before: Line, after: Line) -> bool:
        if not 0.2 * self._space < after.left[0] - before.right[0] < 2 * self._space:
            return False
        return any(
            abs(line.left[0] - before.right[0]) < 0.1 * self._space
            and abs(line.left[1] - before.right[1]) < 0.1 * self._space
            and line.rise > 0.3 * self._space
            for line in self._area.lines
        )

    def _has_hook(self, point: Point) -> bool:
        tolerance = 0.2 * self._space
        return any(
            abs(hook.center_x - point[0]) < tolerance and abs(hook.y1 - point[1]) < tolerance
            for hook in self._area.hooks
        )
