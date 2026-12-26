#stellovate

from __future__ import annotations

from collections.abc import Mapping, Sequence
from fractions import Fraction
from itertools import pairwise, product

from roblox_piano.recognition.beam_groups import beam_groups
from roblox_piano.recognition.columns import COLUMN_WIDTH, SHARED_COLUMN_WIDTH, group_columns
from roblox_piano.recognition.event_times import Anchor, EventTimes, Lengths, count_misaligned
from roblox_piano.recognition.notation import Event, StemDirection
from roblox_piano.recognition.written_lengths import TRIPLET, WrittenLengths

LARGEST_VOICE_SEARCH = 6


def solve_one_voice(
    events: Sequence[Event],
    length: Fraction,
    written: WrittenLengths,
    space: float,
) -> EventTimes | None:
    """Time a staff whose notes follow each other and fill the bar."""
    for durations in written.choices(events):
        times = _fit_one_voice(events, length, durations, space)
        if times is not None:
            return times
    return None


def solve_two_voices(
    events: Sequence[Event],
    length: Fraction,
    written: WrittenLengths,
    space: float,
) -> EventTimes | None:
    """Time a staff whose upward and downward stems each fill the bar."""
    for durations in written.choices(events):
        times = _fit_two_voices(events, length, durations, space)
        if times is not None:
            return times
    return None


def solve_unmarked_triplets(
    events: Sequence[Event],
    length: Fraction,
    written: WrittenLengths,
    anchors: Sequence[Anchor],
    space: float,
) -> EventTimes | None:
    """Time a staff that fills the bar once some of its beams are read as triplets."""
    labelled = written.labelled(events)
    groups = [
        group
        for group in beam_groups(events)
        if len(group) > 1 and all(labelled[id(event)] == event.duration for event in group)
    ]
    if len(groups) > LARGEST_VOICE_SEARCH:
        return None
    solutions: list[tuple[int, int, EventTimes]] = []
    for choice in product((False, True), repeat=len(groups)):
        if not any(choice):
            continue
        durations = dict(labelled)
        for group, is_triplet in zip(groups, choice):
            if is_triplet:
                durations.update({id(event): event.duration * TRIPLET for event in group})
        times = _fit_one_voice(events, length, durations, space) or _fit_two_voices(
            events,
            length,
            durations,
            space,
        )
        if times is not None:
            misaligned = count_misaligned(events, times.starts, anchors, space)
            solutions.append((misaligned, sum(choice), times))
    return min(solutions, key=lambda item: item[:2])[2] if solutions else None


def complete_voices(
    events: Sequence[Event],
    direction: StemDirection,
    durations: Lengths,
    length: Fraction,
    space: float,
) -> list[list[Anchor]]:
    """Every way the stems in one direction can fill the bar, as the x and time of each note."""
    stemmed = [event for event in events if event.stem is direction]
    unclear = [event for event in events if event.stem is StemDirection.NONE]
    if not stemmed or len(unclear) > LARGEST_VOICE_SEARCH:
        return []
    voices: list[list[Anchor]] = []
    for choice in product((True, False), repeat=len(unclear)):
        voice = stemmed + [event for event, is_used in zip(unclear, choice) if is_used]
        if sum((durations[id(event)] for event in voice), Fraction(0)) != length:
            continue
        starts = _follow(voice, durations)[0]
        ordered = sorted(voice, key=lambda item: item.x)
        if all(second.x - first.x > COLUMN_WIDTH * space for first, second in pairwise(ordered)):
            voices.append([(event.x, starts[id(event)]) for event in ordered])
    return voices


def _fit_one_voice(
    events: Sequence[Event],
    length: Fraction,
    durations: Lengths,
    space: float,
) -> EventTimes | None:
    starts: dict[int, Fraction] = {}
    time = Fraction(0)
    for column in group_columns(events, space):
        values = {durations[id(event)] for event in column.events}
        if len(values) > 1:
            return None
        starts.update({id(event): time for event in column.events})
        time += values.pop()
    return EventTimes(starts, durations) if time == length else None


def _fit_two_voices(
    events: Sequence[Event],
    length: Fraction,
    durations: Lengths,
    space: float,
) -> EventTimes | None:
    upper = [event for event in events if event.stem is StemDirection.UP]
    lower = [event for event in events if event.stem is StemDirection.DOWN]
    unclear = [event for event in events if event.stem is StemDirection.NONE]
    if not (upper or unclear) or not (lower or unclear) or len(unclear) > LARGEST_VOICE_SEARCH:
        return None
    for is_upper in product((True, False), repeat=len(unclear)):
        joins_upper = [event for event, side in zip(unclear, is_upper) if side]
        joins_lower = [event for event, side in zip(unclear, is_upper) if not side]
        upper_starts, upper_end = _follow([*upper, *joins_upper], durations)
        lower_starts, lower_end = _follow([*lower, *joins_lower], durations)
        starts = {**upper_starts, **lower_starts}
        if upper_end == lower_end == length and _is_in_order(events, starts, space):
            return EventTimes(starts, durations)
    return None


def _follow(voice: Sequence[Event], durations: Lengths) -> tuple[dict[int, Fraction], Fraction]:
    starts: dict[int, Fraction] = {}
    time = Fraction(0)
    for event in sorted(voice, key=lambda item: item.x):
        starts[id(event)] = time
        time += durations[id(event)]
    return starts, time


def _is_in_order(events: Sequence[Event], starts: Mapping[int, Fraction], space: float) -> bool:
    ordered = sorted(events, key=lambda event: event.x)
    return all(
        starts[id(first)] <= starts[id(second)]
        for index, first in enumerate(ordered)
        for second in ordered[index + 1 :]
        if second.x - first.x > SHARED_COLUMN_WIDTH * space
    )
