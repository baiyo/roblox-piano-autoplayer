#stellovate

from __future__ import annotations

from roblox_piano.recognition.engine.staff_picture import StaffPicture

HEAD_SIDE = 0.55
SIDE_REACH = 0.35
HEAD_BOTTOM = 0.5
FADED_STEM = 1.2
SHORTEST_STEM = 2.0
FREE_END = 0.35
CLEAR_SIDE = 0.4


def has_stem_below(picture: StaffPicture, x: float, y: float) -> bool:
    """Tell if anything like a stem hangs from a head, even a faded one."""
    return any(
        _bottom_of_mark(picture, column, y) - y >= FADED_STEM * picture.space
        for column in _stem_columns(picture, x)
    )


def has_free_stem_below(picture: StaffPicture, x: float, y: float) -> bool:
    """Tell if a stem hangs from a head and ends free, so no beam or flag closes it."""
    return any(_ends_free(picture, column, y) for column in _stem_columns(picture, x))


def _stem_columns(picture: StaffPicture, x: float) -> range:
    reach = round(SIDE_REACH * picture.space)
    middle = round(x - HEAD_SIDE * picture.space)
    return range(middle - reach, middle + reach + 1)


def _bottom_of_mark(picture: StaffPicture, x: int, y: float) -> int:
    bottom = round(y + HEAD_BOTTOM * picture.space)
    while picture.is_marked(x, bottom):
        bottom += 1
    return bottom


def _ends_free(picture: StaffPicture, x: int, y: float) -> bool:
    space = picture.space
    bottom = _bottom_of_mark(picture, x, y)
    if bottom - y < SHORTEST_STEM * space:
        return False
    side = max(round(CLEAR_SIDE * space), 2)
    end_rows = range(bottom - max(round(FREE_END * space), 2), bottom)
    return not any(
        picture.is_marked(x + shift, row) for row in end_rows for shift in (-side, side)
    )
