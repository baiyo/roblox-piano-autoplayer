#stellovate

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from itertools import product

from roblox_piano.recognition.notation import Event, StemDirection, Tuplet

COLUMN_WIDTH = 0.9
SHARED_COLUMN_WIDTH = 1.8
LARGEST_VOICE_SEARCH = 6

Durations = Mapping[int, Fraction]
Starts = dict[int, Fraction]


@dataclass(frozen=True)
class MeasureTiming:
    starts: Starts
    durations: dict[int, Fraction]
    length: Fraction
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class Column:
    x: float
    events: tuple[Event, ...]


class MeasureTimer:
    def __init__(
        self,
        events: Sequence[Event],
        tuplets: Sequence[Tuplet],
        meter: Fraction,
        space: float,
        may_be_short: bool,
    ) -> None:
        self._events = [event for event in events if not event.is_grace]
        self._tuplets = tuplets
        self._meter = meter
        self._space = space
        self._may_be_short = may_be_short

    def solve(self) -> MeasureTiming:
        by_staff: dict[int, list[Event]] = defaultdict(list)
        for event in self._events:
            by_staff[event.staff].append(event)
        for staff, events in by_staff.items():
            if len(events) > 1:
                by_staff[staff] = [event for event in events if not event.fills_measure]
        full_rests = {
            id(events[0])
            for events in by_staff.values()
            if len(events) == 1 and events[0].fills_measure
        }
        length = self._measure_length(by_staff, full_rests)
        starts: Starts = {}
        durations: dict[int, Fraction] = {}
        unsolved: list[int] = []
        for staff, events in sorted(by_staff.items()):
            if events and id(events[0]) in full_rests:
                starts[id(events[0])] = Fraction(0)
                durations[id(events[0])] = length
                continue
            solution = self._solve_sequential(events, length) or self._solve_voices(events, length)
            if solution is None:
                unsolved.append(staff)
                continue
            starts.update(solution[0])
            durations.update(solution[1])
        warnings: list[str] = []
        if unsolved:
            pending = [event for staff in unsolved for event in by_staff[staff]]
            warnings = self._solve_together(pending, by_staff, length, starts, durations)
        if length != self._meter and not self._may_be_short:
            warnings.append(
                f"lasts {float(length):g} beats but the time signature allows {float(self._meter):g}"
            )
        return MeasureTiming(starts, durations, length, tuple(warnings))

    def _measure_length(
        self,
        by_staff: Mapping[int, Sequence[Event]],
        full_rests: set[int],
    ) -> Fraction:
        totals: set[Fraction] = set()
        for events in by_staff.values():
            if not events or id(events[0]) in full_rests:
                continue
            if self._solve_sequential(events, self._meter) is not None:
                return self._meter
            columns = self._columns(events, COLUMN_WIDTH)
            if any(len({event.duration for event in column.events}) > 1 for column in columns):
                return self._meter
            totals.add(sum((column.events[0].duration for column in columns), Fraction(0)))
        if len(totals) != 1:
            return self._meter
        total = totals.pop()
        if total < self._meter or len(by_staff) - len(full_rests) > 1:
            return total
        return self._meter

    def _duration_choices(self, events: Sequence[Event]) -> list[dict[int, Fraction]]:
        plain = {id(event): event.duration for event in events}
        labelled = dict(plain)
        for tuplet in self._tuplets:
            for event in events:
                if self._belongs(event, tuplet):
                    labelled[id(event)] = plain[id(event)] * _tuplet_ratio(tuplet.count)
        inferred = dict(labelled)
        beams: dict[frozenset[int], list[Event]] = defaultdict(list)
        for event in events:
            if event.beams:
                beams[event.beams].append(event)
        for members in beams.values():
            if len(members) == 3 and len({event.duration for event in members}) == 1:
                for event in members:
                    if labelled[id(event)] == plain[id(event)]:
                        inferred[id(event)] = plain[id(event)] * Fraction(2, 3)
        choices: list[dict[int, Fraction]] = []
        for choice in (labelled, plain, inferred):
            if choice not in choices:
                choices.append(choice)
        return choices

    def _belongs(self, event: Event, tuplet: Tuplet) -> bool:
        if event.staff != tuplet.staff:
            return False
        if tuplet.beam is not None:
            return tuplet.beam in event.beams
        margin = 0.8 * self._space
        return tuplet.x0 - margin <= event.x <= tuplet.x1 + 0.2 * self._space

    def _solve_sequential(
        self,
        events: Sequence[Event],
        length: Fraction,
    ) -> tuple[Starts, dict[int, Fraction]] | None:
        for durations in self._duration_choices(events):
            starts: Starts = {}
            time = Fraction(0)
            is_single_voice = True
            for column in self._columns(events, COLUMN_WIDTH):
                values = {durations[id(event)] for event in column.events}
                if len(values) > 1:
                    is_single_voice = False
                    break
                starts.update({id(event): time for event in column.events})
                time += values.pop()
            if is_single_voice and time == length:
                return starts, durations
        return None

    def _solve_voices(
        self,
        events: Sequence[Event],
        length: Fraction,
    ) -> tuple[Starts, dict[int, Fraction]] | None:
        upper = [event for event in events if event.stem is StemDirection.UP]
        lower = [event for event in events if event.stem is StemDirection.DOWN]
        unclear = [event for event in events if event.stem is StemDirection.NONE]
        if not (upper or unclear) or not (lower or unclear) or len(unclear) > LARGEST_VOICE_SEARCH:
            return None
        for durations in self._duration_choices(events):
            for assignment in product((True, False), repeat=len(unclear)):
                starts: Starts = {}
                is_complete = True
                for is_upper, stemmed in ((True, upper), (False, lower)):
                    voice = stemmed + [
                        event for event, side in zip(unclear, assignment) if side is is_upper
                    ]
                    time = Fraction(0)
                    for event in sorted(voice, key=lambda item: item.x):
                        starts[id(event)] = time
                        time += durations[id(event)]
                    is_complete = is_complete and time == length
                if is_complete and self._is_in_order(events, starts):
                    return starts, durations
        return None

    def _is_in_order(self, events: Sequence[Event], starts: Starts) -> bool:
        ordered = sorted(events, key=lambda event: event.x)
        return all(
            starts[id(first)] <= starts[id(second)]
            for index, first in enumerate(ordered)
            for second in ordered[index + 1 :]
            if second.x - first.x > SHARED_COLUMN_WIDTH * self._space
        )

    def _solve_together(
        self,
        pending: Sequence[Event],
        by_staff: Mapping[int, Sequence[Event]],
        length: Fraction,
        starts: Starts,
        durations: dict[int, Fraction],
    ) -> list[str]:
        anchors = [
            (event.x, starts[id(event)])
            for events in by_staff.values()
            for event in events
            if id(event) in starts and not event.fills_measure
        ]
        attempts: list[tuple[int, Starts, dict[int, Fraction]]] = []
        for choice in self._duration_choices(pending):
            for width in (COLUMN_WIDTH, SHARED_COLUMN_WIDTH):
                columns = self._columns(pending, width)
                solution, faults = self._walk_columns(columns, choice, anchors, length)
                if faults == 0:
                    starts.update(solution)
                    durations.update(choice)
                    return []
                attempts.append((faults, solution, choice))
        _, solution, choice = min(attempts, key=lambda attempt: attempt[0])
        starts.update(solution)
        durations.update(choice)
        return ["note lengths do not add up, so its timing is a best guess"]

    def _walk_columns(
        self,
        columns: Sequence[Column],
        durations: Durations,
        anchors: Sequence[tuple[float, Fraction]],
        length: Fraction,
    ) -> tuple[Starts, int]:
        starts: Starts = {}
        endings: dict[int, Counter[Fraction]] = defaultdict(Counter)
        faults = 0
        time = Fraction(0)
        for index, column in enumerate(columns):
            if index > 0:
                following = self._next_time(column, endings, anchors, time)
                if following is None or following >= length:
                    faults += 2
                    following = self._interpolate(column.x, columns, length, time)
                time = following
            for event in column.events:
                starts[id(event)] = time
                end = time + durations[id(event)]
                endings[event.staff][end] += 1
                if end > length:
                    faults += 1
        for counter in endings.values():
            if max(counter) != length:
                faults += 1
        return starts, faults

    def _next_time(
        self,
        column: Column,
        endings: Mapping[int, Counter[Fraction]],
        anchors: Sequence[tuple[float, Fraction]],
        time: Fraction,
    ) -> Fraction | None:
        candidates = sorted(
            {end for counter in endings.values() for end in counter if end > time}
        )
        for x, anchor_time in anchors:
            if abs(x - column.x) < COLUMN_WIDTH * self._space and anchor_time in candidates:
                return anchor_time
        staves = {event.staff for event in column.events}
        for candidate in candidates:
            if all(endings.get(staff, Counter())[candidate] > 0 for staff in staves):
                return candidate
        return candidates[0] if candidates else None

    def _interpolate(
        self,
        x: float,
        columns: Sequence[Column],
        length: Fraction,
        time: Fraction,
    ) -> Fraction:
        span = columns[-1].x - columns[0].x + 2 * self._space
        guess = Fraction(round(float(length) * 4 * (x - columns[0].x) / span), 4)
        return min(max(guess, time), max(length - Fraction(1, 4), Fraction(0)))

    def _columns(self, events: Sequence[Event], width: float) -> list[Column]:
        groups: list[list[Event]] = []
        for event in sorted(events, key=lambda item: item.x):
            if groups and self._shares_column(groups[-1], event, width):
                groups[-1].append(event)
            else:
                groups.append([event])
        return [Column(group[0].x, tuple(group)) for group in groups]

    def _shares_column(self, group: Sequence[Event], event: Event, width: float) -> bool:
        distance = event.x - group[0].x
        if distance < COLUMN_WIDTH * self._space:
            return True
        if distance >= width * self._space:
            return False
        directions = {member.stem for member in group if member.staff == event.staff}
        return bool(directions) and StemDirection.NONE not in directions | {event.stem} and (
            event.stem not in directions
        )


def _tuplet_ratio(count: int) -> Fraction:
    if count in (2, 4):
        return Fraction(3, count)
    normal = 1
    while normal * 2 < count:
        normal *= 2
    return Fraction(normal, count)
