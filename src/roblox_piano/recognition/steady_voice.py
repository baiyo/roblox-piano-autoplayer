#stellovate

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction
from itertools import pairwise, product

from roblox_piano.recognition.beam_groups import beam_groups
from roblox_piano.recognition.columns import COLUMN_WIDTH, group_columns
from roblox_piano.recognition.event_times import (
    Anchor,
    EventTimes,
    anchors_of,
    count_misaligned,
)
from roblox_piano.recognition.notation import Event, StemDirection
from roblox_piano.recognition.staff_voices import complete_voices
from roblox_piano.recognition.written_lengths import TRIPLET, WrittenLengths

COLLIDING_HEADS_WIDTH = 1.4
STEM_DIRECTIONS = (StemDirection.UP, StemDirection.DOWN)


def follow_steady_voice(
    staves: Sequence[Sequence[Event]],
    length: Fraction,
    current: EventTimes,
    written: WrittenLengths,
    space: float,
) -> EventTimes | None:
    """Time every note against one voice that fills the bar, if that beats the current times."""
    events = [event for staff in staves for event in staff]
    durations = written.labelled(events)
    best: EventTimes | None = None
    best_score = _score(events, current, space)
    for staff in staves:
        for direction in STEM_DIRECTIONS:
            for guide in complete_voices(staff, direction, written.labelled(staff), length, space):
                times = _time_against(guide, events, length, durations, space)
                score = _score(events, times, space)
                if score > best_score:
                    best, best_score = times, score
    return _with_fitting_ends(events, best, length) if best is not None else None


def _score(events: Sequence[Event], times: EventTimes, space: float) -> tuple[int, int]:
    steady_steps = sum(
        times.starts[id(second)] == times.end_of(first)
        for group in beam_groups(events)
        for first, second in pairwise(group)
    )
    anchors = anchors_of(events, times.starts)
    return steady_steps, -count_misaligned(events, times.starts, anchors, space)


def _time_against(
    guide: Sequence[Anchor],
    events: Sequence[Event],
    length: Fraction,
    durations: dict[int, Fraction],
    space: float,
) -> EventTimes:
    end = (max(event.x for event in events) + 2 * space, length)
    starts = {
        id(event): _time_at(_true_x(event, events, guide, space), guide, end, space)
        for event in events
    }
    times = EventTimes(starts, durations)
    for staff, direction in product(sorted({event.staff for event in events}), STEM_DIRECTIONS):
        voice = [
            event
            for event in events
            if event.staff == staff and event.stem in (direction, StemDirection.NONE)
        ]
        times = _with_hidden_triplets(voice, times, guide, space)
    return times


def _time_at(x: float, guide: Sequence[Anchor], end: Anchor, space: float) -> Fraction:
    closest = min(guide, key=lambda item: abs(item[0] - x))
    if abs(closest[0] - x) < COLUMN_WIDTH * space:
        return closest[1]
    before = max((item for item in guide if item[0] < x), default=None)
    if before is None:
        return Fraction(0)
    after = min((item for item in guide if item[0] > x), default=end)
    share = (x - before[0]) / (after[0] - before[0])
    time = float(before[1]) + share * float(after[1] - before[1])
    coarse = Fraction(round(time * 4), 4)
    return coarse if abs(float(coarse) - time) < 0.08 else Fraction(round(time * 12), 12)


def _true_x(event: Event, events: Sequence[Event], guide: Sequence[Anchor], space: float) -> float:
    """A note pushed aside by one it would touch belongs where that other note is."""
    if _is_on_guide(event, guide, space):
        return event.x
    beside = [
        other.x
        for other in events
        if other.staff == event.staff
        and {event.stem, other.stem} == {StemDirection.UP, StemDirection.DOWN}
        and abs(other.x - event.x) < COLLIDING_HEADS_WIDTH * space
        and _is_on_guide(other, guide, space)
        and _heads_collide(event, other)
    ]
    return min(beside, key=lambda x: abs(x - event.x), default=event.x)


def _is_on_guide(event: Event, guide: Sequence[Anchor], space: float) -> bool:
    return any(abs(x - event.x) < COLUMN_WIDTH * space for x, _ in guide)


def _with_hidden_triplets(
    voice: Sequence[Event],
    times: EventTimes,
    guide: Sequence[Anchor],
    space: float,
) -> EventTimes:
    starts, durations = dict(times.starts), dict(times.durations)
    anchored = {id(event) for event in voice if _is_on_guide(event, guide, space)}
    columns = group_columns(voice, space)
    for first, second, third, following in zip(columns, columns[1:], columns[2:], columns[3:]):
        inner = [*second.events, *third.events]
        if len(inner) != 2 or any(id(event) in anchored for event in inner):
            continue
        if not {id(first.events[0]), id(following.events[0])} <= anchored:
            continue
        unit = inner[0].duration
        opening = next((event for event in first.events if event.duration == unit), None)
        start = starts[id(first.events[0])]
        if opening is None or starts[id(following.events[0])] - start != 2 * unit:
            continue
        for index, event in enumerate((opening, *inner)):
            if event.duration == durations[id(event)] == unit:
                durations[id(event)] = unit * TRIPLET
                starts[id(event)] = start + index * durations[id(event)]
    return EventTimes(starts, durations)


def _with_fitting_ends(events: Sequence[Event], times: EventTimes, length: Fraction) -> EventTimes:
    """Hold a tied note until the note it is tied to, and let nothing sound past the bar."""
    durations = dict(times.durations)
    for event in events:
        start = times.starts[id(event)]
        tied_starts = [
            times.starts[id(other)]
            for other in events
            if times.starts[id(other)] > start and _continues_tie(event, other)
        ]
        if tied_starts:
            durations[id(event)] = min(tied_starts) - start
        elif any(head.starts_tie for head in event.heads):
            durations[id(event)] = length - start
        else:
            durations[id(event)] = min(durations[id(event)], length - start)
    return EventTimes(times.starts, durations)


def _heads_collide(event: Event, other: Event) -> bool:
    return any(
        abs(first.position - second.position) <= 1
        for first in event.heads
        for second in other.heads
    )


def _continues_tie(event: Event, other: Event) -> bool:
    return event.staff == other.staff and any(
        first.starts_tie and second.ends_tie and first.position == second.position
        for first in event.heads
        for second in other.heads
    )
