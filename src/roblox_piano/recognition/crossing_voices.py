#stellovate

from __future__ import annotations

from collections.abc import Mapping, Sequence
from fractions import Fraction
from itertools import product

from roblox_piano.recognition.beam_groups import beam_groups
from roblox_piano.recognition.columns import COLUMN_WIDTH, SHARED_COLUMN_WIDTH
from roblox_piano.recognition.notation import Event, StemDirection
from roblox_piano.recognition.written_lengths import TRIPLET

LARGEST_TRIPLET_SEARCH = 6
TRIPLET_GROUP_SIZES = (3, 6)

Times = dict[int, Fraction]


def solve_crossing_voices(
    events: Sequence[Event],
    length: Fraction,
    durations: Mapping[int, Fraction],
    space: float,
) -> tuple[Times, Times] | None:
    """Time voices that wander from one staff to the other while long notes are held."""
    held = [event for event in events if durations[id(event)] == length]
    moving = [event for event in events if durations[id(event)] != length]
    if len({event.staff for event in moving}) < 2:
        return None
    upper = [event for event in moving if event.stem is StemDirection.UP]
    lower = [event for event in moving if event.stem is StemDirection.DOWN]
    divisions = [[moving]]
    if upper and lower and len(upper) + len(lower) == len(moving):
        divisions.append([upper, lower])
    for voices in divisions:
        starts: Times = {id(event): Fraction(0) for event in held}
        lengths = dict(durations)
        solutions = [_fit_voice(voice, length, durations, space) for voice in voices]
        for solution in solutions:
            if solution is not None:
                starts.update(solution[0])
                lengths.update(solution[1])
        if all(solutions) and _is_in_order(moving, starts, space):
            return starts, lengths
    return None


def _fit_voice(
    voice: Sequence[Event],
    length: Fraction,
    durations: Mapping[int, Fraction],
    space: float,
) -> tuple[Times, Times] | None:
    groups = beam_groups(voice)
    marked = dict(durations)
    plain_groups: list[list[Event]] = []
    for group in groups:
        ratios = {durations[id(event)] / event.duration for event in group}
        written = {event.duration for event in group}
        if len(ratios) == 2 and Fraction(1) in ratios and len(written) == 1:
            ratio = min(ratios)
            if len(group) % ratio.denominator == 0:
                marked.update({id(event): event.duration * ratio for event in group})
        elif ratios == {Fraction(1)} and len(written) == 1 and len(group) in TRIPLET_GROUP_SIZES:
            plain_groups.append(group)
    if len(plain_groups) > LARGEST_TRIPLET_SEARCH:
        return None
    for choice in sorted(product((False, True), repeat=len(plain_groups)), key=sum):
        lengths = dict(marked)
        for group, is_triplet in zip(plain_groups, choice):
            if is_triplet:
                lengths.update({id(event): event.duration * TRIPLET for event in group})
        starts = _follow(voice, length, lengths, space)
        if starts is not None:
            return starts, {id(event): lengths[id(event)] for event in voice}
    return None


def _follow(
    voice: Sequence[Event],
    length: Fraction,
    lengths: Mapping[int, Fraction],
    space: float,
) -> Times | None:
    starts: Times = {}
    time = Fraction(0)
    column: list[Event] = []
    for event in sorted(voice, key=lambda item: item.x):
        if column and event.x - column[0].x >= COLUMN_WIDTH * space:
            time += lengths[id(column[0])]
            column = []
        if column and lengths[id(event)] != lengths[id(column[0])]:
            return None
        column.append(event)
        starts[id(event)] = time
    if not column or time + lengths[id(column[0])] != length:
        return None
    return starts


def _is_in_order(events: Sequence[Event], starts: Times, space: float) -> bool:
    return all(
        starts[id(first)] < starts[id(second)]
        for first in events
        for second in events
        if second.x - first.x > SHARED_COLUMN_WIDTH * space
    )
