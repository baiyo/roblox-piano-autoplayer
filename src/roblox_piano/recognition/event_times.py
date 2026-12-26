#stellovate

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction

from roblox_piano.recognition.notation import Event

Lengths = Mapping[int, Fraction]
Anchor = tuple[float, Fraction]


@dataclass(frozen=True)
class EventTimes:
    """When events start and how long they last, by the id of the event."""

    starts: Mapping[int, Fraction]
    durations: Mapping[int, Fraction]

    def replaced_by(self, other: EventTimes) -> EventTimes:
        return EventTimes(
            {**self.starts, **other.starts},
            {**self.durations, **other.durations},
        )

    def end_of(self, event: Event) -> Fraction:
        return self.starts[id(event)] + self.durations[id(event)]


def anchors_of(events: Iterable[Event], starts: Mapping[int, Fraction]) -> list[Anchor]:
    return [
        (event.x, starts[id(event)])
        for event in events
        if id(event) in starts and not event.fills_measure
    ]


def count_misaligned(
    events: Sequence[Event],
    starts: Mapping[int, Fraction],
    anchors: Sequence[Anchor],
    space: float,
) -> int:
    return sum(
        1
        for event in events
        for x, time in anchors
        if abs(x - event.x) < 0.5 * space and time != starts[id(event)]
    )
