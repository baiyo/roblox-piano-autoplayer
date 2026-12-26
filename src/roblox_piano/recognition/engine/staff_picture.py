#stellovate

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

STEPS = "CDEFGAB"
PITCH_OF_CLEF_LINE = {
    "G": ("G", 4),
    "F": ("F", 3),
    "C": ("C", 4),
}
HEAD_HALF_WIDTH = 0.55
HEAD_HALF_HEIGHT = 0.35
LARGEST_HEAD_SHIFT = 1.1
WHITE = 255


@dataclass(frozen=True)
class StaffLines:
    """The heights of the five lines of one staff at one place, from top to bottom."""

    x: float
    heights: tuple[float, ...]


class StaffPicture:
    """The picture of one system, with the places where its staves are drawn."""

    def __init__(
        self,
        rows: Sequence[Sequence[int]],
        lines: Sequence[Sequence[StaffLines]],
        dark_below: int,
        marked_below: int,
    ) -> None:
        self._rows = rows
        self._lines = lines
        self._dark_below = dark_below
        self._marked_below = marked_below
        first = lines[0][0].heights
        self.space = (first[-1] - first[0]) / (len(first) - 1)

    @property
    def staff_count(self) -> int:
        return len(self._lines)

    def is_dark(self, x: float, y: float) -> bool:
        return self._shade(x, y) < self._dark_below

    def is_marked(self, x: float, y: float) -> bool:
        """Tell if anything is drawn here, thin grey stems included."""
        return self._shade(x, y) < self._marked_below

    def height_of(self, staff: int, x: float, steps_below_top: int) -> float:
        nearest = min(self._lines[staff], key=lambda place: abs(place.x - x)).heights
        space = (nearest[-1] - nearest[0]) / (len(nearest) - 1)
        return nearest[0] + steps_below_top * space / 2

    def distance_to_line(self, staff: int, x: float, y: float) -> float:
        nearest = min(self._lines[staff], key=lambda place: abs(place.x - x)).heights
        return min(abs(y - height) for height in nearest) / self.space

    def find_head(self, x: float, y: float) -> tuple[float, float]:
        """Move a rough place onto the blackest head shape beside it, and tell how black it is."""
        reach = round(LARGEST_HEAD_SHIFT * self.space)
        places = [
            (self._head_ink(x + shift, y), -abs(shift), x + shift)
            for shift in range(-reach, reach + 1)
        ]
        ink, _, found = max(places)
        return found, ink

    def _shade(self, x: float, y: float) -> int:
        row, column = round(y), round(x)
        if not 0 <= row < len(self._rows) or not 0 <= column < len(self._rows[row]):
            return WHITE
        return self._rows[row][column]

    def _head_ink(self, x: float, y: float) -> float:
        half_width = max(round(HEAD_HALF_WIDTH * self.space), 1)
        half_height = max(round(HEAD_HALF_HEIGHT * self.space), 1)
        spots = [
            (x + dx, y + dy)
            for dx in range(-half_width, half_width + 1)
            for dy in range(-half_height, half_height + 1)
            if (dx / (half_width + 0.5)) ** 2 + (dy / (half_height + 0.5)) ** 2 <= 1
        ]
        return sum(self.is_dark(*spot) for spot in spots) / len(spots)


def steps_below_top_line(pitch: str, clef: str) -> int:
    """Count lines and spaces from the top line down to a written pitch such as C4."""
    sign, line = clef.removeprefix("clef_")[0], int(clef.removeprefix("clef_")[1])
    step, octave = PITCH_OF_CLEF_LINE[sign]
    clef_height = 7 * octave + STEPS.index(step)
    pitch_height = 7 * int(pitch[1]) + STEPS.index(pitch[0])
    return clef_height - pitch_height + 2 * (5 - line)
