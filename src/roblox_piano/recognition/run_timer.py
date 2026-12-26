#stellovate

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from itertools import product

from roblox_piano.recognition.beam_runs import BeamRun, find_beam_runs
from roblox_piano.recognition.columns import (
    COLUMN_WIDTH,
    DISPLACED_COLUMN_WIDTH,
    SHARED_COLUMN_WIDTH,
)
from roblox_piano.recognition.notation import Event, StemDirection
from roblox_piano.recognition.written_lengths import TRIPLET

MISALIGNED_WIDTH = 0.5
SMALLEST_TUPLET = 3
LARGEST_BEAT_DIVISION = 2
MIXED_TUPLET_RATIO = Fraction(4, 5)
LONG_RUN = 12
TUPLET_LENGTHS = (
    Fraction(1, 2),
    Fraction(1),
    Fraction(3, 2),
    Fraction(2),
    Fraction(3),
    Fraction(4),
)
LARGEST_SEARCH = 1500
LARGEST_SLIP = Fraction(1, 8)
LARGEST_SOFT_FAULTS = 2

Signature = tuple[Fraction, int, int, bool]


@dataclass(frozen=True)
class RunShape:
    leading_rests: int
    has_trailing_rest: bool
    ratio: Fraction


@dataclass(frozen=True)
class RunTiming:
    starts: dict[int, Fraction]
    durations: dict[int, Fraction]
    length: Fraction
    hard_faults: int
    soft_faults: int
    off_beat_runs: int
    squeezed_runs: int
    has_guessed_start: bool

    @property
    def cost(self) -> tuple[int, int, int, int]:
        return self.hard_faults, self.soft_faults, self.off_beat_runs, self.squeezed_runs


class RunTimer:
    """Time a measure whose beams hold more notes than the bar allows, as unmarked tuplets do."""

    def __init__(
        self,
        events: Sequence[Event],
        durations: Mapping[int, Fraction],
        space: float,
    ) -> None:
        self._events = [event for event in events if not event.fills_measure]
        self._durations = durations
        self._space = space
        self._runs = find_beam_runs(self._events, space)
        self._openings = _first_events(self._events)

    def solve(self, length: Fraction | None) -> RunTiming | None:
        shapes = {self._signature(run): self._shapes(run) for run in self._runs}
        searches = 1
        for choices in shapes.values():
            searches *= len(choices)
        if not shapes or searches > LARGEST_SEARCH:
            return None
        timings = [
            self._place(dict(zip(shapes, choice)), length) for choice in product(*shapes.values())
        ]
        best = min(timings, key=lambda timing: timing.cost)
        is_sound = (
            best.hard_faults == 0
            and best.soft_faults <= LARGEST_SOFT_FAULTS
            and best.off_beat_runs == 0
        )
        return best if is_sound else None

    def _signature(self, run: BeamRun) -> Signature:
        return (
            self._written_length(run),
            len(run.columns),
            len(run.leading_rests),
            run.trailing_rest is not None,
        )

    def _written_length(self, run: BeamRun) -> Fraction:
        return sum((self._column_length(column) for column in run.columns), Fraction(0))

    def _column_length(self, column: Sequence[Event]) -> Fraction:
        return min(self._durations[id(event)] for event in column)

    def _shapes(self, run: BeamRun) -> list[RunShape]:
        shapes = [RunShape(0, False, Fraction(1))]
        if len(run.columns) == 1:
            return shapes
        if len(run.columns) < SMALLEST_TUPLET:
            shapes.append(RunShape(0, False, TRIPLET))
        for leading, has_trailing in product(
            range(len(run.leading_rests) + 1),
            {False, run.trailing_rest is not None},
        ):
            whole = run.with_rests(leading, has_trailing)
            if len(whole.columns) < SMALLEST_TUPLET:
                continue
            written = self._written_length(whole)
            shapes.extend(
                RunShape(leading, has_trailing, target / written)
                for target in TUPLET_LENGTHS
                if target < written < 2 * target
                and self._is_likely_tuplet(whole, target / written)
            )
        return shapes

    def _is_likely_tuplet(self, run: BeamRun, ratio: Fraction) -> bool:
        is_even = len({self._column_length(column) for column in run.columns}) == 1
        return is_even or ratio <= MIXED_TUPLET_RATIO or len(run.columns) >= LONG_RUN

    def _place(
        self,
        shapes: Mapping[Signature, RunShape],
        length: Fraction | None,
    ) -> RunTiming:
        starts: dict[int, Fraction] = {}
        durations = dict(self._durations)
        placed: list[Event] = []
        hard = soft = guessed = off_beat = squeezed = 0
        runs: list[tuple[BeamRun, Fraction]] = []
        absorbed: set[int] = set()
        for run in self._runs:
            shape = shapes[self._signature(run)]
            whole = run.with_rests(shape.leading_rests, shape.has_trailing_rest)
            inner = {id(event) for event in run.events}
            absorbed.update(id(event) for event in whole.events if id(event) not in inner)
            runs.append((whole, shape.ratio))
            squeezed += shape.ratio != 1
        for run, ratio in sorted(runs, key=lambda item: (item[0].x, -len(item[0].columns))):
            if len(run.columns) == 1 and id(run.columns[0][0]) in absorbed:
                continue
            start, overlaps, guesses = self._start_of(run, placed, starts, durations)
            hard += start is None
            soft += overlaps
            guessed += guesses
            time = start if start is not None else max(starts.values(), default=Fraction(0))
            for column in run.columns:
                for event in column:
                    starts[id(event)] = time
                    durations[id(event)] = self._durations[id(event)] * ratio
                    placed.append(event)
                time += self._column_length(column) * ratio
            if ratio != 1:
                off_beat += time.denominator > LARGEST_BEAT_DIVISION
        hard += self._order_faults(starts)
        guessed += self._misalignments(starts)
        soft += guessed
        if length is not None:
            endings = self._endings(starts, durations)
            gaps = [length - ending for ending in endings]
            hard += sum(gap < -LARGEST_SLIP for gap in gaps)
            hard += all(abs(gap) > LARGEST_SLIP for gap in gaps)
            soft += sum(gap > LARGEST_SLIP for gap in gaps)
        end = max((starts[key] + durations[key] for key in starts), default=Fraction(0))
        return RunTiming(
            starts,
            durations,
            length or end,
            hard,
            soft,
            off_beat,
            squeezed,
            guessed > 0,
        )

    def _start_of(
        self,
        run: BeamRun,
        placed: Sequence[Event],
        starts: Mapping[int, Fraction],
        durations: Mapping[int, Fraction],
    ) -> tuple[Fraction | None, int, int]:
        """Return the start, how often it cuts a voice short, and how often it is only a guess."""
        first = run.columns[0][0]
        if not placed:
            return Fraction(0), 0, 0
        reach = COLUMN_WIDTH * self._space
        same_voice = [
            event
            for event in placed
            if event.staff == first.staff and event.stem is first.stem and event.x < first.x - reach
        ]
        previous = max(same_voice, key=lambda event: event.x, default=None)
        voice_end = (
            starts[id(previous)] + durations[id(previous)] if previous is not None else None
        )
        aligned = [event for event in placed if self._shares_column(event, first)]
        if aligned:
            nearest = min(
                aligned,
                key=lambda event: (not event.heads, abs(event.x - first.x)),
            )
            start = starts[id(nearest)]
            if voice_end is not None and 0 < abs(voice_end - start) <= LARGEST_SLIP:
                return voice_end, 0, 0
            return start, int(voice_end is not None and voice_end > start), 0
        margin = 0.0 if first.heads else SHARED_COLUMN_WIDTH * self._space
        lower = max(
            (starts[id(event)] for event in placed if event.x < first.x - margin),
            default=Fraction(0),
        )
        upper = min((starts[id(event)] for event in placed if event.x > first.x), default=None)
        choices = [
            event
            for event in placed
            if event.x < first.x
            and starts[id(event)] + durations[id(event)] > lower
            and (upper is None or starts[id(event)] + durations[id(event)] < upper)
        ]
        if not choices:
            return self._between(first, placed, starts), 0, 1
        best = max(
            choices,
            key=lambda event: (
                event.staff == first.staff and event.stem is first.stem,
                event.staff == first.staff and StemDirection.NONE in (event.stem, first.stem),
                -(starts[id(event)] + durations[id(event)]),
                event.staff == first.staff,
                event.x,
            ),
        )
        return starts[id(best)] + durations[id(best)], 0, 0

    def _between(
        self,
        event: Event,
        placed: Sequence[Event],
        starts: Mapping[int, Fraction],
    ) -> Fraction | None:
        before = max(
            (other for other in placed if other.x < event.x),
            key=lambda other: other.x,
            default=None,
        )
        after = min(
            (other for other in placed if other.x > event.x),
            key=lambda other: other.x,
            default=None,
        )
        if before is None or after is None or starts[id(before)] >= starts[id(after)]:
            return None
        return (starts[id(before)] + starts[id(after)]) / 2

    def _shares_column(self, event: Event, other: Event) -> bool:
        distance = abs(event.x - other.x) / self._space
        is_displaced = event.staff == other.staff and {event.stem, other.stem} == {
            StemDirection.UP,
            StemDirection.DOWN,
        }
        is_opening = {id(event), id(other)} <= self._openings and bool(event.heads) != bool(
            other.heads
        )
        is_loose = is_displaced or is_opening
        return distance < (DISPLACED_COLUMN_WIDTH if is_loose else COLUMN_WIDTH)

    def _order_faults(self, starts: Mapping[int, Fraction]) -> int:
        ordered = sorted(
            (event for event in self._events if event.heads),
            key=lambda event: event.x,
        )
        faults = 0
        latest: Fraction | None = None
        waiting: list[Event] = []
        for event in ordered:
            while waiting and event.x - waiting[0].x > SHARED_COLUMN_WIDTH * self._space:
                start = starts[id(waiting.pop(0))]
                latest = start if latest is None else max(latest, start)
            faults += latest is not None and starts[id(event)] <= latest
            waiting.append(event)
        return faults

    def _misalignments(self, starts: Mapping[int, Fraction]) -> int:
        ordered = sorted(
            (event for event in self._events if event.heads),
            key=lambda event: event.x,
        )
        return sum(
            second.x - first.x < MISALIGNED_WIDTH * self._space
            and abs(starts[id(first)] - starts[id(second)]) > LARGEST_SLIP
            for first, second in zip(ordered, ordered[1:])
        )

    def _endings(
        self,
        starts: Mapping[int, Fraction],
        durations: Mapping[int, Fraction],
    ) -> list[Fraction]:
        endings: dict[int, Fraction] = {}
        for run in find_beam_runs(self._events, self._space):
            staves = {event.staff for event in run.events}
            end = max(starts[id(event)] + durations[id(event)] for event in run.events)
            for staff in staves:
                endings[staff] = max(endings.get(staff, Fraction(0)), end)
        return list(endings.values())


def _first_events(events: Sequence[Event]) -> set[int]:
    first_by_staff: dict[int, Event] = {}
    for event in sorted(events, key=lambda item: item.x):
        first_by_staff.setdefault(event.staff, event)
    return {id(event) for event in first_by_staff.values()}
