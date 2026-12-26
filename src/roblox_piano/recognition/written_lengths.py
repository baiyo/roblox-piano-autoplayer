#stellovate

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from fractions import Fraction

from roblox_piano.recognition.notation import Event, StemDirection, Tuplet

TRIPLET = Fraction(2, 3)
TUPLET_MARGIN = 0.8


class WrittenLengths:
    """The lengths that the notes and tuplet numbers of a bar can stand for."""

    def __init__(self, tuplets: Sequence[Tuplet], space: float) -> None:
        self._tuplets = tuplets
        self._space = space

    def labelled(self, events: Sequence[Event]) -> dict[int, Fraction]:
        lengths = {id(event): event.duration for event in events}
        for tuplet in self._tuplets:
            for event in events:
                if self._belongs(event, tuplet):
                    lengths[id(event)] = event.duration * _tuplet_ratio(tuplet.count)
        return lengths

    def choices(self, events: Sequence[Event]) -> list[dict[int, Fraction]]:
        plain = {id(event): event.duration for event in events}
        labelled = self.labelled(events)
        distinct: list[dict[int, Fraction]] = []
        for choice in (
            labelled,
            plain,
            _with_beamed_triplets(events, labelled),
            self._with_mirrored_tuplets(events, labelled),
        ):
            if choice not in distinct:
                distinct.append(choice)
        return distinct

    def are_kept_by(self, durations: Mapping[int, Fraction], events: Sequence[Event]) -> bool:
        return all(
            durations[id(event)] == event.duration
            or any(
                self._belongs(event, tuplet) or self._is_under(event, tuplet)
                for tuplet in self._tuplets
            )
            for event in events
            if id(event) in durations and not event.fills_measure
        )

    def share_tuplet(self, first: Event, second: Event) -> bool:
        return any(
            self._belongs(first, tuplet) and self._belongs(second, tuplet)
            for tuplet in self._tuplets
        )

    def _with_mirrored_tuplets(
        self,
        events: Sequence[Event],
        labelled: Mapping[int, Fraction],
    ) -> dict[int, Fraction]:
        mirrored = dict(labelled)
        for tuplet in self._tuplets:
            for event in events:
                if labelled[id(event)] == event.duration and self._is_under(event, tuplet):
                    mirrored[id(event)] = event.duration * _tuplet_ratio(tuplet.count)
        return mirrored

    def _is_under(self, event: Event, tuplet: Tuplet) -> bool:
        columns = [member.x for member in tuplet.members] or [tuplet.x0, tuplet.x1]
        margin = TUPLET_MARGIN * self._space
        return (
            event.staff != tuplet.staff
            and min(columns) - margin <= event.x <= max(columns) + 0.2 * self._space
        )

    def _belongs(self, event: Event, tuplet: Tuplet) -> bool:
        if tuplet.members:
            return event in tuplet.members
        if event.staff != tuplet.staff:
            return False
        if tuplet.beam is not None:
            return tuplet.beam in event.beams
        margin = TUPLET_MARGIN * self._space
        stem_offset = 1.2 * self._space if event.stem is StemDirection.UP else 0.0
        return (
            tuplet.x0 - margin <= event.x + stem_offset
            and event.x <= tuplet.x1 + 0.2 * self._space
        )


def _with_beamed_triplets(
    events: Sequence[Event],
    labelled: Mapping[int, Fraction],
) -> dict[int, Fraction]:
    inferred = dict(labelled)
    beams: dict[frozenset[int], list[Event]] = defaultdict(list)
    for event in events:
        if event.beams:
            beams[event.beams].append(event)
    for members in beams.values():
        if len(members) == 3 and len({event.duration for event in members}) == 1:
            for event in members:
                if labelled[id(event)] == event.duration:
                    inferred[id(event)] = event.duration * TRIPLET
    return inferred


def _tuplet_ratio(count: int) -> Fraction:
    if count in (2, 4):
        return Fraction(3, count)
    normal = 1
    while normal * 2 < count:
        normal *= 2
    return Fraction(normal, count)
