#stellovate

from __future__ import annotations

from collections.abc import Mapping, Sequence
from fractions import Fraction

from roblox_piano.recognition.beam_groups import beam_groups
from roblox_piano.recognition.columns import COLUMN_WIDTH, SHARED_COLUMN_WIDTH
from roblox_piano.recognition.event_times import EventTimes, Lengths
from roblox_piano.recognition.notation import Event
from roblox_piano.recognition.written_lengths import WrittenLengths

SAME_STEM_WIDTH = 0.3


def solve_beam_blocks(
    staves: Sequence[Sequence[Event]],
    meter: Fraction,
    written: WrittenLengths,
    space: float,
) -> tuple[EventTimes, Fraction] | None:
    """Place whole beams from left to right, and find how long the bar is from where they end."""
    events = [event for staff in staves for event in staff]
    solutions: list[tuple[tuple[int, bool, int], EventTimes, Fraction]] = []
    for durations in written.choices(events):
        times, faults = _place_blocks(events, durations, written, space)
        endings = [max(times.end_of(event) for event in staff) for staff in staves if staff]
        length = max(endings)
        sounding_length = max(
            (times.end_of(event) for event in events if event.heads),
            default=length,
        )
        if sounding_length <= meter:
            length = meter
        elif len(set(endings)) > 1:
            faults += 1
        cost = (faults, length != meter, _count_open_rests(events, times, length))
        solutions.append((cost, times, length))
    (faults, _, _), times, length = min(solutions, key=lambda item: item[0])
    return (times, length) if faults == 0 else None


def _place_blocks(
    events: Sequence[Event],
    durations: Lengths,
    written: WrittenLengths,
    space: float,
) -> tuple[EventTimes, int]:
    starts: dict[int, Fraction] = {}
    faults = 0
    for block in sorted(beam_groups(events), key=lambda group: (group[0].x, -len(group))):
        placed = [event for event in events if id(event) in starts]
        start = _block_start(block[0], placed, EventTimes(starts, durations), written, space)
        if start is None:
            start = max(starts.values(), default=Fraction(0))
            faults += 1
        for event in block:
            starts[id(event)] = start
            start += durations[id(event)]
    return EventTimes(starts, durations), faults + _count_order_faults(events, starts, space)


def _block_start(
    first: Event,
    placed: Sequence[Event],
    times: EventTimes,
    written: WrittenLengths,
    space: float,
) -> Fraction | None:
    if not placed:
        return Fraction(0)
    within_tuplet = [
        event
        for event in placed
        if event.x < first.x - COLUMN_WIDTH * space
        and event.staff == first.staff
        and written.share_tuplet(event, first)
    ]
    if within_tuplet:
        return times.end_of(max(within_tuplet, key=lambda event: event.x))
    aligned = [event for event in placed if abs(event.x - first.x) < COLUMN_WIDTH * space]
    if aligned:
        closest = min(aligned, key=lambda event: (not event.heads, abs(event.x - first.x)))
        return times.starts[id(closest)]
    before = [event for event in placed if event.x < first.x]
    after = [event for event in placed if event.x > first.x]
    earliest = max((times.starts[id(event)] for event in before), default=Fraction(0))
    latest = min((times.starts[id(event)] for event in after), default=None)
    choices = [
        event
        for event in before
        if times.end_of(event) > earliest and (latest is None or times.end_of(event) < latest)
    ]
    if not choices:
        return None
    previous = max(
        choices,
        key=lambda event: (
            event.staff == first.staff and event.stem is first.stem,
            event.staff == first.staff,
            event.x,
        ),
    )
    return times.end_of(previous)


def _count_order_faults(
    events: Sequence[Event],
    starts: Mapping[int, Fraction],
    space: float,
) -> int:
    sounding = sorted((event for event in events if event.heads), key=lambda event: event.x)
    return sum(
        _is_out_of_order(event, later, starts, space)
        for index, event in enumerate(sounding)
        for later in sounding[index + 1 :]
    )


def _is_out_of_order(
    event: Event,
    later: Event,
    starts: Mapping[int, Fraction],
    space: float,
) -> bool:
    gap = (later.x - event.x) / space
    delay = starts[id(later)] - starts[id(event)]
    if gap > SHARED_COLUMN_WIDTH:
        return delay <= 0
    if gap > COLUMN_WIDTH:
        return delay < 0
    return gap < SAME_STEM_WIDTH and later.stem is event.stem and delay != 0


def _count_open_rests(events: Sequence[Event], times: EventTimes, length: Fraction) -> int:
    """Count the rests that end before anything follows them in their own staff."""
    onsets = {(event.staff, times.starts[id(event)]) for event in events}
    ends = [(event.staff, times.end_of(event)) for event in events if not event.heads]
    return sum(end not in onsets and end[1] != length for end in ends)
