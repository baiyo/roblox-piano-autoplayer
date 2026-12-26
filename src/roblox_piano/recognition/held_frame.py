#stellovate

from __future__ import annotations

from collections.abc import Mapping, Sequence
from fractions import Fraction

from roblox_piano.recognition.columns import COLUMN_WIDTH, DISPLACED_COLUMN_WIDTH
from roblox_piano.recognition.notation import Event

SHORTEST_HELD = Fraction(1)

Times = dict[int, Fraction]


def spread_under_held_notes(
    events: Sequence[Event],
    durations: Mapping[int, Fraction],
    length: Fraction,
    space: float,
) -> tuple[Times, Times] | None:
    """Fit free runs evenly between the long notes when their written lengths overfill the bar."""
    held = [event for event in events if _is_held(event, durations)]
    moving = [event for event in events if not _is_held(event, durations)]
    if not held or not moving:
        return None
    frame = _columns(held, space)
    starts: Times = {}
    lengths = dict(durations)
    time = Fraction(0)
    for index, column in enumerate(frame):
        is_last = index == len(frame) - 1
        values = [durations[id(event)] for event in column]
        span = max(values) if is_last else min(values)
        left = column[0].x - COLUMN_WIDTH * space if index > 0 else float("-inf")
        right = frame[index + 1][0].x - COLUMN_WIDTH * space if not is_last else float("inf")
        run = _columns([event for event in moving if left <= event.x < right], space)
        if not _fills(run, column, durations, span, space):
            return None
        starts.update({id(event): time for event in column})
        step = span / len(run)
        for position, members in enumerate(run):
            starts.update({id(event): time + position * step for event in members})
            lengths.update({id(event): step for event in members})
        time += span
    return (starts, lengths) if time == length else None


def _is_held(event: Event, durations: Mapping[int, Fraction]) -> bool:
    return bool(event.heads) and not event.beams and durations[id(event)] >= SHORTEST_HELD


def _fills(
    run: Sequence[Sequence[Event]],
    column: Sequence[Event],
    durations: Mapping[int, Fraction],
    span: Fraction,
    space: float,
) -> bool:
    values = {durations[id(event)] for members in run for event in members}
    return (
        len(values) == 1
        and len(run) * values.pop() >= span
        and run[0][0].x - column[0].x < DISPLACED_COLUMN_WIDTH * space
    )


def _columns(events: Sequence[Event], space: float) -> list[list[Event]]:
    columns: list[list[Event]] = []
    for event in sorted(events, key=lambda item: item.x):
        if columns and event.x - columns[-1][0].x < COLUMN_WIDTH * space:
            columns[-1].append(event)
        else:
            columns.append([event])
    return columns
