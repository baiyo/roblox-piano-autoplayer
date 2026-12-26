#stellovate

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from fractions import Fraction

from roblox_piano.recognition.columns import (
    COLUMN_WIDTH,
    SHARED_COLUMN_WIDTH,
    Column,
    group_columns,
)
from roblox_piano.recognition.event_times import Anchor, EventTimes, Lengths
from roblox_piano.recognition.notation import Event
from roblox_piano.recognition.written_lengths import WrittenLengths


def walk_columns(
    events: Sequence[Event],
    length: Fraction,
    written: WrittenLengths,
    anchors: Sequence[Anchor],
    space: float,
) -> tuple[EventTimes, bool]:
    """Time all columns from left to right. The answer also says if that is only a best guess."""
    attempts: list[tuple[int, EventTimes]] = []
    for durations in written.choices(events):
        for width in (COLUMN_WIDTH, SHARED_COLUMN_WIDTH):
            columns = group_columns(events, space, width)
            starts, faults = _walk(columns, durations, anchors, length, space)
            attempts.append((faults, EventTimes(starts, durations)))
            if faults == 0:
                return attempts[-1][1], False
    return min(attempts, key=lambda attempt: attempt[0])[1], True


def _walk(
    columns: Sequence[Column],
    durations: Lengths,
    anchors: Sequence[Anchor],
    length: Fraction,
    space: float,
) -> tuple[dict[int, Fraction], int]:
    starts: dict[int, Fraction] = {}
    endings: dict[int, Counter[Fraction]] = defaultdict(Counter)
    faults = 0
    time = Fraction(0)
    for index, column in enumerate(columns):
        if index > 0:
            following = _next_time(column, endings, anchors, time, space)
            if following is None or following >= length:
                faults += 2
                following = _interpolate(column.x, columns, length, time, space)
            time = following
        for event in column.events:
            starts[id(event)] = time
            end = time + durations[id(event)]
            endings[event.staff][end] += 1
            if end > length:
                faults += 1
    faults += sum(max(counter) != length for counter in endings.values())
    return starts, faults


def _next_time(
    column: Column,
    endings: Mapping[int, Counter[Fraction]],
    anchors: Sequence[Anchor],
    time: Fraction,
    space: float,
) -> Fraction | None:
    candidates = sorted({end for counter in endings.values() for end in counter if end > time})
    for x, anchor_time in anchors:
        if abs(x - column.x) < COLUMN_WIDTH * space and anchor_time in candidates:
            return anchor_time
    staves = {event.staff for event in column.events}
    for candidate in candidates:
        if all(endings.get(staff, Counter())[candidate] > 0 for staff in staves):
            return candidate
    return candidates[0] if candidates else None


def _interpolate(
    x: float,
    columns: Sequence[Column],
    length: Fraction,
    time: Fraction,
    space: float,
) -> Fraction:
    span = columns[-1].x - columns[0].x + 2 * space
    guess = Fraction(round(float(length) * 4 * (x - columns[0].x) / span), 4)
    return min(max(guess, time), max(length - Fraction(1, 4), Fraction(0)))
