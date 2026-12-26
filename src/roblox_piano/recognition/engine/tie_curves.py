#stellovate

from __future__ import annotations

from collections.abc import Iterator

from roblox_piano.recognition.engine.staff_picture import StaffPicture

HEAD_EDGE = 0.6
SMALLEST_GAP = 0.8
END_DISTANCES = (0.1, 0.25, 0.4, 0.55, 0.7, 0.85, 1.0)
CURVE_HEIGHTS = (0.25, 0.35, 0.45, 0.6, 0.8, 1.0)
END_SHIFTS = (-0.4, -0.1, 0.2, 0.5)
THICKEST_CURVE = 0.42
STAFF_LINE_REACH = 0.14
STAFF_LINE_WORTH = 0.25


def tie_curve_strength(
    picture: StaffPicture,
    staff: int,
    first: tuple[float, float],
    second: tuple[float, float],
) -> float:
    """Tell how completely the best level arc between two heads is drawn, from 0 to 1."""
    space = picture.space
    left, right = first[0] + HEAD_EDGE * space, second[0] - HEAD_EDGE * space
    if right - left < SMALLEST_GAP * space:
        return 0.0
    worth: dict[tuple[int, int], float] = {}
    best = 0.0
    for arc in _arcs((left, first[1]), (right, second[1]), space):
        drawn = 0.0
        for spot in arc:
            if spot not in worth:
                worth[spot] = _curve_worth(picture, staff, spot)
            drawn += worth[spot]
        best = max(best, drawn / len(arc))
    return best


def _arcs(
    left: tuple[float, float],
    right: tuple[float, float],
    space: float,
) -> Iterator[list[tuple[int, int]]]:
    for start_shift in END_SHIFTS:
        for end_shift in END_SHIFTS:
            start, end = left[0] + start_shift * space, right[0] - end_shift * space
            count = round(end - start)
            if count < SMALLEST_GAP * space:
                continue
            for distance in END_DISTANCES:
                for height in CURVE_HEIGHTS:
                    for side in (-space, space):
                        yield [
                            (
                                round(start + index),
                                round(
                                    left[1]
                                    + (right[1] - left[1]) * index / count
                                    + side * (distance + height * _bow(index / count))
                                ),
                            )
                            for index in range(count + 1)
                        ]


def _bow(way: float) -> float:
    return 4 * way * (1 - way)


def _curve_worth(picture: StaffPicture, staff: int, spot: tuple[int, int]) -> float:
    """Count a thin dark spot fully, a bare staff line a little, and thick shapes not at all."""
    x, y = spot
    if not picture.is_dark(x, y):
        return 0.0
    longest = THICKEST_CURVE * picture.space
    top = bottom = y
    while picture.is_dark(x, top - 1) and bottom - top <= longest:
        top -= 1
    while picture.is_dark(x, bottom + 1) and bottom - top <= longest:
        bottom += 1
    if bottom - top + 1 > longest + 1:
        return 0.0
    on_line = picture.distance_to_line(staff, x, (top + bottom) / 2) < STAFF_LINE_REACH
    return STAFF_LINE_WORTH if on_line else 1.0
