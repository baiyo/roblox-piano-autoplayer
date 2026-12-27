#stellovate

from __future__ import annotations

from roblox_piano.recognition.expression_area import ExpressionArea, Line
from roblox_piano.recognition.geometry import Box, Point
from roblox_piano.recognition.notation import NoteHead

SHORTEST_SLIDE = 1.5
LEAST_RISE = 0.3
LARGEST_PIECE = 2.0
PIECE_GAP = 0.5
FEWEST_PIECES = 4


class SlideFinder:
    """Find the straight or wavy line of a glissando between two notes."""

    def __init__(self, area: ExpressionArea) -> None:
        self._area = area
        self._space = area.space

    def find(self) -> None:
        for line in [*self._area.lines, *self._wavy_lines()]:
            if line.width < SHORTEST_SLIDE * self._space or abs(line.rise) < LEAST_RISE * self._space:
                continue
            start = self._head_beside(line.left, is_start=True)
            end = self._head_beside(line.right, is_start=False)
            if start is None or end is None or start.staff != end.staff:
                continue
            if (end.position - start.position) * line.rise > 0:
                start.slides_to = end

    def _head_beside(self, point: Point, *, is_start: bool) -> NoteHead | None:
        choices: list[tuple[float, int, NoteHead]] = []
        for event in self._area.note_events:
            for head in event.heads:
                box = head.box
                gap = point[0] - box.x1 if is_start else box.x0 - point[0]
                drop = abs(box.center_y - point[1])
                is_near = -0.4 * self._space < gap < (1.2 if is_start else 2.0) * self._space
                if is_near and drop < 1.1 * self._space and not event.is_grace:
                    choices.append((max(gap, 0) + drop, id(head), head))
        return min(choices)[2] if choices else None

    def _wavy_lines(self) -> list[Line]:
        pieces = [
            shape.box
            for shape in self._area.shapes
            if not self._area.is_used(shape)
            and shape.box.width < LARGEST_PIECE * self._space
            and shape.box.height < LARGEST_PIECE * self._space
        ]
        pieces.extend(
            line_box
            for line_box in (_box_of(line) for line in self._area.lines)
            if line_box.width < LARGEST_PIECE * self._space
        )
        chains: list[list[Box]] = []
        for piece in sorted(pieces, key=lambda box: box.x0):
            chain = next((chain for chain in chains if self._continues(chain[-1], piece)), None)
            if chain is None:
                chains.append([piece])
            else:
                chain.append(piece)
        return [_line_through(chain) for chain in chains if len(chain) >= FEWEST_PIECES]

    def _continues(self, last: Box, piece: Box) -> bool:
        reach = PIECE_GAP * self._space
        return (
            abs(piece.x0 - last.x1) < reach
            and abs(piece.width - last.width) < 0.2 * self._space
            and abs(piece.height - last.height) < 0.2 * self._space
            and abs(piece.center_y - last.center_y) < last.height + reach
        )


def _box_of(line: Line) -> Box:
    top, bottom = sorted((line.left[1], line.right[1]))
    return Box(line.left[0], top, line.right[0], bottom)


def _line_through(chain: list[Box]) -> Line:
    first, last = chain[0], chain[-1]
    return Line((first.x0, first.center_y), (last.x1, last.center_y))
