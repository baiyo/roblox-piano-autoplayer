#stellovate

from __future__ import annotations

from collections.abc import Mapping, Sequence
from fractions import Fraction

from roblox_piano.recognition.beam_groups import beam_groups
from roblox_piano.recognition.notation import Event

SAME_TIME_WIDTH = 0.5
LATER_WIDTH = 0.9

Times = dict[int, Fraction]
Anchor = tuple[Event, Fraction]


def place_around_hidden_rests(
    events: Sequence[Event],
    length: Fraction,
    durations: Mapping[int, Fraction],
    timed: Sequence[Anchor],
    space: float,
) -> Times | None:
    """Time a staff whose second voice leaves out its rests, using the notes already timed.

    Every beamed run must have exactly one start that agrees with the timed notes around it and
    lets it end where another note starts or where the measure ends.
    """
    if not timed or any(not event.heads for event in events):
        return None
    starts: Times = {}
    anchors = list(timed)
    endings = {time for _, time in timed} | {length}
    for group in sorted(beam_groups(events), key=lambda members: members[0].x):
        total = sum((durations[id(event)] for event in group), Fraction(0))
        unit = min(durations[id(event)] for event in group)
        choices: list[Times] = []
        for step in range(int((length - total) / unit) + 1):
            times = _sequence(group, step * unit, durations)
            if step * unit + total in endings and _agrees(group, times, anchors, space):
                choices.append(times)
        if len(choices) != 1:
            return None
        starts.update(choices[0])
        anchors.extend((event, choices[0][id(event)]) for event in group)
    return starts


def _sequence(group: Sequence[Event], start: Fraction, durations: Mapping[int, Fraction]) -> Times:
    times: Times = {}
    for event in group:
        times[id(event)] = start
        start += durations[id(event)]
    return times


def _agrees(
    group: Sequence[Event],
    times: Times,
    anchors: Sequence[Anchor],
    space: float,
) -> bool:
    for event in group:
        for anchor, anchor_time in anchors:
            distance = (event.x - anchor.x) / space
            time = times[id(event)]
            if abs(distance) < SAME_TIME_WIDTH and time != anchor_time:
                return False
            if distance > LATER_WIDTH and time <= anchor_time:
                return False
            if distance < -LATER_WIDTH and time >= anchor_time:
                return False
    return True
