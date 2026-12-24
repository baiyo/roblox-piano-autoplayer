#stellovate

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from fractions import Fraction

from roblox_piano.recognition.beam_groups import beam_groups
from roblox_piano.recognition.notation import Event

WITHOUT_DOT = Fraction(2, 3)


def drop_borrowed_dots(events: Sequence[Event]) -> list[Event]:
    """Undot beamed notes whose head is shared with another voice when that evens out the run."""
    undotted: dict[int, Event] = {}
    for group in beam_groups([event for event in events if event.beams]):
        lengths = {
            id(event): event.duration * WITHOUT_DOT
            for event in group
            if event.duration.numerator == 3 and _shares_heads(event, events)
        }
        written = sum((event.duration for event in group), Fraction(0))
        evened = sum((lengths.get(id(event), event.duration) for event in group), Fraction(0))
        if evened.denominator < written.denominator:
            undotted.update(
                {
                    id(event): replace(event, duration=lengths[id(event)])
                    for event in group
                    if id(event) in lengths
                }
            )
    return [undotted.get(id(event), event) for event in events]


def _shares_heads(event: Event, events: Sequence[Event]) -> bool:
    return any(
        other is not event and not set(event.heads).isdisjoint(other.heads) for other in events
    )
