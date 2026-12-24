#stellovate

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from itertools import product

from roblox_piano.recognition.beam_groups import beam_groups
from roblox_piano.recognition.crossing_voices import solve_crossing_voices
from roblox_piano.recognition.hidden_rests import place_around_hidden_rests
from roblox_piano.recognition.notation import Event, StemDirection, Tuplet
from roblox_piano.recognition.run_timer import RunTimer

COLUMN_WIDTH = 0.9
SHARED_COLUMN_WIDTH = 1.8
DISPLACED_COLUMN_WIDTH = 1.4
LARGEST_VOICE_SEARCH = 6
CLEARLY_LONGER = Fraction(5, 4)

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
        is_free: bool = False,
    ) -> None:
        self._events = [event for event in events if not event.is_grace]
        self._tuplets = tuplets
        self._meter = meter
        self._space = space
        self._may_be_short = may_be_short
        self._is_free = is_free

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
        if self._is_free:
            free = self._solve_runs(full_rests, None)
            if free is not None:
                return free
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
        anchors = self._anchors(starts)
        for staff in list(unsolved):
            guess = self._solve_unmarked_triplets(by_staff[staff], length, anchors)
            if guess is not None:
                unsolved.remove(staff)
                starts.update(guess[0])
                durations.update(guess[1])
        if unsolved:
            crossing = self._solve_crossing_voices(by_staff, full_rests, length)
            if crossing is not None:
                unsolved.clear()
                starts.update(crossing[0])
                durations.update(crossing[1])
        for staff in list(unsolved):
            timed = [(event, starts[id(event)]) for event in self._events if id(event) in starts]
            written = self._duration_choices(by_staff[staff])[0]
            placed = place_around_hidden_rests(by_staff[staff], length, written, timed, self._space)
            if placed is not None:
                unsolved.remove(staff)
                starts.update(placed)
                durations.update(written)
        if unsolved:
            pending = [event for staff in unsolved for event in by_staff[staff]]
            warnings = self._solve_together(pending, length, starts, durations)
            if warnings:
                blocks = self._solve_blocks(by_staff, full_rests)
                if blocks is not None:
                    warnings = []
                    starts.update(blocks[0])
                    durations.update(blocks[1])
                    length = blocks[2]
                    durations.update({event_id: length for event_id in full_rests})
                else:
                    guess = self._follow_steady_voice(by_staff, length, starts, durations)
                    if guess is not None:
                        starts.update(guess[0])
                        durations.update(guess[1])
        if not warnings and not self._keeps_written(durations):
            blocks = self._solve_blocks(by_staff, full_rests)
            if blocks is not None and blocks[2] == length and self._keeps_written(blocks[1]):
                starts.update(blocks[0])
                durations.update(blocks[1])
            else:
                guess = self._follow_steady_voice(by_staff, length, starts, durations)
                if guess is not None:
                    starts.update(guess[0])
                    durations.update(guess[1])
        is_overfull = length > self._meter and not self._may_be_short
        if warnings or length < self._meter or is_overfull:
            squeezed = self._solve_runs(full_rests, self._meter)
            if squeezed is None and warnings:
                squeezed = self._solve_runs(full_rests, 2 * self._meter)
            if squeezed is None and warnings:
                free = self._solve_runs(full_rests, None)
                if free is not None and not 1 < free.length / self._meter < CLEARLY_LONGER:
                    squeezed = free
            if squeezed is not None:
                return squeezed
        if length != self._meter and not self._may_be_short:
            warnings.append(
                f"lasts {float(length):g} beats but the time signature allows {float(self._meter):g}"
            )
        return MeasureTiming(starts, durations, length, tuple(warnings))

    def _solve_crossing_voices(
        self,
        by_staff: Mapping[int, Sequence[Event]],
        full_rests: set[int],
        length: Fraction,
    ) -> tuple[Starts, dict[int, Fraction]] | None:
        events = [
            event for members in by_staff.values() for event in members if id(event) not in full_rests
        ]
        return solve_crossing_voices(
            events,
            length,
            self._duration_choices(events)[0],
            self._space,
        )

    def _solve_runs(self, full_rests: set[int], length: Fraction | None) -> MeasureTiming | None:
        written = self._duration_choices(self._events)[0]
        timing = RunTimer(self._events, written, self._space).solve(length)
        if timing is None:
            return None
        starts = dict(timing.starts)
        durations = dict(timing.durations)
        for event_id in full_rests:
            starts[event_id] = Fraction(0)
            durations[event_id] = timing.length
        return MeasureTiming(starts, durations, timing.length, ())

    def _keeps_written(self, durations: Durations) -> bool:
        return all(
            durations[id(event)] == event.duration
            or any(
                self._belongs(event, tuplet) or self._is_under(event, tuplet)
                for tuplet in self._tuplets
            )
            for event in self._events
            if id(event) in durations and not event.fills_measure
        )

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
        mirrored = dict(labelled)
        for tuplet in self._tuplets:
            for event in events:
                if labelled[id(event)] == plain[id(event)] and self._is_under(event, tuplet):
                    mirrored[id(event)] = plain[id(event)] * _tuplet_ratio(tuplet.count)
        choices: list[dict[int, Fraction]] = []
        for choice in (labelled, plain, inferred, mirrored):
            if choice not in choices:
                choices.append(choice)
        return choices

    def _is_under(self, event: Event, tuplet: Tuplet) -> bool:
        columns = [member.x for member in tuplet.members] or [tuplet.x0, tuplet.x1]
        margin = 0.8 * self._space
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
        margin = 0.8 * self._space
        stem_offset = 1.2 * self._space if event.stem is StemDirection.UP else 0.0
        return (
            tuplet.x0 - margin <= event.x + stem_offset
            and event.x <= tuplet.x1 + 0.2 * self._space
        )

    def _solve_sequential(
        self,
        events: Sequence[Event],
        length: Fraction,
    ) -> tuple[Starts, dict[int, Fraction]] | None:
        for durations in self._duration_choices(events):
            solution = self._fit_sequence(events, length, durations)
            if solution is not None:
                return solution
        return None

    def _fit_sequence(
        self,
        events: Sequence[Event],
        length: Fraction,
        durations: dict[int, Fraction],
    ) -> tuple[Starts, dict[int, Fraction]] | None:
        starts: Starts = {}
        time = Fraction(0)
        for column in self._columns(events, COLUMN_WIDTH):
            values = {durations[id(event)] for event in column.events}
            if len(values) > 1:
                return None
            starts.update({id(event): time for event in column.events})
            time += values.pop()
        return (starts, durations) if time == length else None

    def _anchors(self, starts: Starts) -> list[tuple[float, Fraction]]:
        return [
            (event.x, starts[id(event)])
            for event in self._events
            if id(event) in starts and not event.fills_measure
        ]

    def _solve_unmarked_triplets(
        self,
        events: Sequence[Event],
        length: Fraction,
        anchors: Sequence[tuple[float, Fraction]],
    ) -> tuple[Starts, dict[int, Fraction]] | None:
        labelled = self._duration_choices(events)[0]
        groups = [
            group
            for group in beam_groups(events)
            if len(group) > 1 and all(labelled[id(event)] == event.duration for event in group)
        ]
        if len(groups) > LARGEST_VOICE_SEARCH:
            return None
        solutions: list[tuple[int, int, tuple[Starts, dict[int, Fraction]]]] = []
        for choice in product((False, True), repeat=len(groups)):
            durations = dict(labelled)
            for group, is_triplet in zip(groups, choice):
                if is_triplet:
                    durations.update({id(event): event.duration * Fraction(2, 3) for event in group})
            solution = self._fit_sequence(events, length, durations) or self._fit_voices(
                events,
                length,
                durations,
            )
            if any(choice) and solution is not None:
                solutions.append(
                    (self._misalignment(events, solution[0], anchors), sum(choice), solution)
                )
        return min(solutions, key=lambda item: item[:2])[2] if solutions else None

    def _misalignment(
        self,
        events: Sequence[Event],
        starts: Starts,
        anchors: Sequence[tuple[float, Fraction]],
    ) -> int:
        return sum(
            1
            for event in events
            for x, time in anchors
            if abs(x - event.x) < 0.5 * self._space and time != starts[id(event)]
        )

    def _solve_blocks(
        self,
        by_staff: Mapping[int, Sequence[Event]],
        full_rests: set[int],
    ) -> tuple[Starts, dict[int, Fraction], Fraction] | None:
        events = [
            event for members in by_staff.values() for event in members if id(event) not in full_rests
        ]
        solutions: list[tuple[int, bool, int, tuple[Starts, dict[int, Fraction], Fraction]]] = []
        for index, durations in enumerate(self._duration_choices(events)):
            starts, faults = self._place_blocks(events, durations)
            endings = {
                staff: max(starts[id(event)] + durations[id(event)] for event in members)
                for staff, members in by_staff.items()
                if members and id(members[0]) not in full_rests
            }
            length = max(endings.values())
            sounding_length = max(
                (starts[id(event)] + durations[id(event)] for event in events if event.heads),
                default=length,
            )
            if sounding_length <= self._meter:
                length = self._meter
            elif len(set(endings.values())) > 1:
                faults += 1
            solutions.append((faults, length != self._meter, index, (starts, durations, length)))
        faults, _, _, solution = min(solutions, key=lambda item: item[:3])
        return solution if faults == 0 else None

    def _follow_steady_voice(
        self,
        by_staff: Mapping[int, Sequence[Event]],
        length: Fraction,
        fallback: Starts,
        fallback_durations: Durations,
    ) -> tuple[Starts, dict[int, Fraction]] | None:
        guides: list[list[tuple[float, Fraction]]] = []
        for events in by_staff.values():
            durations = self._duration_choices(events)[0]
            for direction in (StemDirection.UP, StemDirection.DOWN):
                guides.extend(self._complete_voices(events, direction, durations, length))
        events = [
            event for members in by_staff.values() for event in members if not event.fills_measure
        ]
        durations = self._duration_choices(events)[0]
        best_score = self._timing_score(events, fallback, fallback_durations)
        best_durations = durations
        starts: Starts | None = None
        for guide in guides:
            timed = {
                id(event): self._time_at(self._true_x(event, events, guide), guide, length)
                for event in events
            }
            spread = dict(durations)
            self._spread_hidden_triplets(events, timed, spread, guide)
            score = self._timing_score(events, timed, spread)
            if score > best_score:
                best_score = score
                starts = timed
                best_durations = spread
        if starts is None:
            return None
        durations = best_durations
        for event in events:
            start = starts[id(event)]
            limit = length - start
            if any(head.starts_tie for head in event.heads):
                limit = min(
                    (
                        starts[id(other)] - start
                        for other in events
                        if starts[id(other)] > start and _continues_tie(event, other)
                    ),
                    default=limit,
                )
                durations[id(event)] = limit
            durations[id(event)] = min(durations[id(event)], limit)
        return starts, durations

    def _timing_score(
        self,
        events: Sequence[Event],
        starts: Starts,
        durations: Durations,
    ) -> tuple[int, int]:
        anchors = [(event.x, starts[id(event)]) for event in events]
        return (
            _steadiness(events, starts, durations),
            -self._misalignment(events, starts, anchors),
        )

    def _true_x(
        self,
        event: Event,
        events: Sequence[Event],
        guide: Sequence[tuple[float, Fraction]],
    ) -> float:
        if self._is_on_guide(event, guide):
            return event.x
        beside = [
            other.x
            for other in events
            if other.staff == event.staff
            and {event.stem, other.stem} == {StemDirection.UP, StemDirection.DOWN}
            and abs(other.x - event.x) < DISPLACED_COLUMN_WIDTH * self._space
            and self._is_on_guide(other, guide)
            and _heads_collide(event, other)
        ]
        return min(beside, key=lambda x: abs(x - event.x), default=event.x)

    def _is_on_guide(self, event: Event, guide: Sequence[tuple[float, Fraction]]) -> bool:
        return any(abs(x - event.x) < COLUMN_WIDTH * self._space for x, _ in guide)

    def _spread_hidden_triplets(
        self,
        events: Sequence[Event],
        starts: Starts,
        durations: dict[int, Fraction],
        guide: Sequence[tuple[float, Fraction]],
    ) -> None:
        anchored = {id(event) for event in events if self._is_on_guide(event, guide)}
        for staff, direction in product(
            sorted({event.staff for event in events}),
            (StemDirection.UP, StemDirection.DOWN),
        ):
            voice = [
                event
                for event in events
                if event.staff == staff and event.stem in (direction, StemDirection.NONE)
            ]
            columns = self._columns(voice, COLUMN_WIDTH)
            for first, second, third, following in zip(
                columns,
                columns[1:],
                columns[2:],
                columns[3:],
            ):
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
                        durations[id(event)] = unit * Fraction(2, 3)
                        starts[id(event)] = start + index * durations[id(event)]

    def _complete_voices(
        self,
        events: Sequence[Event],
        direction: StemDirection,
        durations: Durations,
        length: Fraction,
    ) -> list[list[tuple[float, Fraction]]]:
        stemmed = [event for event in events if event.stem is direction]
        unclear = [event for event in events if event.stem is StemDirection.NONE]
        if not stemmed or len(unclear) > LARGEST_VOICE_SEARCH:
            return []
        guides: list[list[tuple[float, Fraction]]] = []
        for choice in product((True, False), repeat=len(unclear)):
            voice = stemmed + [event for event, is_used in zip(unclear, choice) if is_used]
            if sum((durations[id(event)] for event in voice), Fraction(0)) != length:
                continue
            guide: list[tuple[float, Fraction]] = []
            time = Fraction(0)
            for event in sorted(voice, key=lambda item: item.x):
                guide.append((event.x, time))
                time += durations[id(event)]
            if all(
                second[0] - first[0] > COLUMN_WIDTH * self._space
                for first, second in zip(guide, guide[1:])
            ):
                guides.append(guide)
        return guides

    def _time_at(
        self,
        x: float,
        guide: Sequence[tuple[float, Fraction]],
        length: Fraction,
    ) -> Fraction:
        closest = min(guide, key=lambda item: abs(item[0] - x))
        if abs(closest[0] - x) < COLUMN_WIDTH * self._space:
            return closest[1]
        before = max((item for item in guide if item[0] < x), default=None)
        if before is None:
            return Fraction(0)
        right = max(event.x for event in self._events) + 2 * self._space
        after = min((item for item in guide if item[0] > x), default=(right, length))
        share = (x - before[0]) / (after[0] - before[0])
        time = float(before[1]) + share * float(after[1] - before[1])
        coarse = Fraction(round(time * 4), 4)
        return coarse if abs(float(coarse) - time) < 0.08 else Fraction(round(time * 12), 12)

    def _place_blocks(
        self,
        events: Sequence[Event],
        durations: Durations,
    ) -> tuple[Starts, int]:
        starts: Starts = {}
        faults = 0
        for block in sorted(beam_groups(events), key=lambda group: (group[0].x, -len(group))):
            start = self._block_start(block, events, starts, durations)
            if start is None:
                start = max(
                    (starts[id(event)] for event in events if id(event) in starts),
                    default=Fraction(0),
                )
                faults += 1
            for event in block:
                starts[id(event)] = start
                start += durations[id(event)]
        sounding = sorted((event for event in events if event.heads), key=lambda event: event.x)
        for index, event in enumerate(sounding):
            for later in sounding[index + 1 :]:
                gap = (later.x - event.x) / self._space
                is_reversed = starts[id(later)] < starts[id(event)]
                is_same_column = gap < 0.3 and later.stem is event.stem
                if (gap > SHARED_COLUMN_WIDTH and starts[id(later)] <= starts[id(event)]) or (
                    is_same_column and starts[id(later)] != starts[id(event)]
                ):
                    faults += 1
                elif gap > COLUMN_WIDTH and is_reversed:
                    faults += 1
        return starts, faults

    def _block_start(
        self,
        block: Sequence[Event],
        events: Sequence[Event],
        starts: Starts,
        durations: Durations,
    ) -> Fraction | None:
        placed = [event for event in events if id(event) in starts]
        if not placed:
            return Fraction(0)
        first = block[0]
        within_tuplet = [
            event
            for event in placed
            if event.x < first.x - COLUMN_WIDTH * self._space
            and event.staff == first.staff
            and any(
                self._belongs(event, tuplet) and self._belongs(first, tuplet)
                for tuplet in self._tuplets
            )
        ]
        if within_tuplet:
            last = max(within_tuplet, key=lambda event: event.x)
            return starts[id(last)] + durations[id(last)]
        aligned = [event for event in placed if abs(event.x - first.x) < COLUMN_WIDTH * self._space]
        if aligned:
            closest = min(aligned, key=lambda event: (not event.heads, abs(event.x - first.x)))
            return starts[id(closest)]
        earliest = max(
            (starts[id(event)] for event in placed if event.x < first.x),
            default=Fraction(0),
        )
        latest = min(
            (starts[id(event)] for event in placed if event.x > first.x),
            default=None,
        )
        choices = [
            event
            for event in placed
            if event.x < first.x
            and starts[id(event)] + durations[id(event)] > earliest
            and (latest is None or starts[id(event)] + durations[id(event)] < latest)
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
        return starts[id(previous)] + durations[id(previous)]

    def _solve_voices(
        self,
        events: Sequence[Event],
        length: Fraction,
    ) -> tuple[Starts, dict[int, Fraction]] | None:
        for durations in self._duration_choices(events):
            solution = self._fit_voices(events, length, durations)
            if solution is not None:
                return solution
        return None

    def _fit_voices(
        self,
        events: Sequence[Event],
        length: Fraction,
        durations: dict[int, Fraction],
    ) -> tuple[Starts, dict[int, Fraction]] | None:
        upper = [event for event in events if event.stem is StemDirection.UP]
        lower = [event for event in events if event.stem is StemDirection.DOWN]
        unclear = [event for event in events if event.stem is StemDirection.NONE]
        if not (upper or unclear) or not (lower or unclear) or len(unclear) > LARGEST_VOICE_SEARCH:
            return None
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
        length: Fraction,
        starts: Starts,
        durations: dict[int, Fraction],
    ) -> list[str]:
        anchors = self._anchors(starts)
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


def _steadiness(events: Sequence[Event], starts: Starts, durations: Durations) -> int:
    return sum(
        starts[id(second)] - starts[id(first)] == durations[id(first)]
        for group in beam_groups(events)
        for first, second in zip(group, group[1:])
    )


def _tuplet_ratio(count: int) -> Fraction:
    if count in (2, 4):
        return Fraction(3, count)
    normal = 1
    while normal * 2 < count:
        normal *= 2
    return Fraction(normal, count)
