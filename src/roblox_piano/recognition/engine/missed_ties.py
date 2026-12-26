#stellovate

from __future__ import annotations

from collections.abc import Iterator, Sequence

from roblox_piano.recognition.engine.placed_notes import PlacedNote
from roblox_piano.recognition.engine.staff_picture import StaffPicture
from roblox_piano.recognition.engine.tie_curves import tie_curve_strength

CURVE_START, CURVE_STOP = "slurStart", "slurStop"
SURE_CURVE = 0.9
HINTED_CURVE = 0.3


def find_missed_ties(
    notes: Sequence[PlacedNote],
    measure_ends: Sequence[object],
    picture: StaffPicture,
) -> list[tuple[PlacedNote, PlacedNote]]:
    """Pair equal notes which touch in time and have the curve of a tie between their heads."""
    return [
        (first, second)
        for first, second in _touching_pairs(notes, measure_ends)
        if tie_curve_strength(picture, first.staff, (first.x, first.y), (second.x, second.y))
        >= (HINTED_CURVE if CURVE_START in first.token.slur else SURE_CURVE)
    ]


def _touching_pairs(
    notes: Sequence[PlacedNote],
    measure_ends: Sequence[object],
) -> Iterator[tuple[PlacedNote, PlacedNote]]:
    for first in notes:
        for second in notes:
            if (
                not first.is_grace
                and not second.is_grace
                and first.staff == second.staff
                and first.token.pitch == second.token.pitch
                and second.token.lift in (first.token.lift, "_")
                and first.x < second.x
                and _touch(first, second, measure_ends)
            ):
                yield first, second


def _touch(first: PlacedNote, second: PlacedNote, measure_ends: Sequence[object]) -> bool:
    if first.measure == second.measure:
        return first.end == second.start
    return (
        first.measure + 1 == second.measure
        and second.start == 0
        and first.end == measure_ends[first.measure]
    )
