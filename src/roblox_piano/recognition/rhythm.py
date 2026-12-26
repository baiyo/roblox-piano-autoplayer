#stellovate

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction

from roblox_piano.recognition.beam_blocks import solve_beam_blocks
from roblox_piano.recognition.column_walk import walk_columns
from roblox_piano.recognition.columns import group_columns
from roblox_piano.recognition.crossing_voices import solve_crossing_voices
from roblox_piano.recognition.event_times import EventTimes, anchors_of
from roblox_piano.recognition.held_frame import spread_under_held_notes
from roblox_piano.recognition.hidden_rests import place_around_hidden_rests
from roblox_piano.recognition.hidden_triplet_bar import is_hidden_triplet_bar
from roblox_piano.recognition.notation import Event, StemDirection, Tuplet
from roblox_piano.recognition.run_timer import RunTimer
from roblox_piano.recognition.staff_voices import (
    complete_voices,
    solve_one_voice,
    solve_two_voices,
    solve_unmarked_triplets,
)
from roblox_piano.recognition.steady_voice import follow_steady_voice
from roblox_piano.recognition.written_lengths import TRIPLET, WrittenLengths

CLEARLY_LONGER = Fraction(5, 4)
BEST_GUESS = "note lengths do not add up, so its timing is a best guess"


@dataclass(frozen=True)
class MeasureTiming:
    starts: Mapping[int, Fraction]
    durations: Mapping[int, Fraction]
    length: Fraction
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class Draft:
    """A bar timed from its written lengths, or as near to them as it gets."""

    times: EventTimes
    length: Fraction
    is_guess: bool = False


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
        self._written = WrittenLengths(tuplets, space)
        self._meter = meter
        self._space = space
        self._may_be_short = may_be_short
        self._is_free = is_free
        self._full_rests: list[Event] = []
        self._staves: dict[int, list[Event]] = {}
        self._split_staves()

    def solve(self) -> MeasureTiming:
        if self._is_free:
            cadenza = self._solve_runs(None)
            if cadenza is not None:
                return cadenza
        draft = self._draft()
        for strategy in self._strategies_for(draft):
            timing = strategy(draft)
            if timing is not None:
                return timing
        return self._finish(draft)

    def _strategies_for(
        self,
        draft: Draft,
    ) -> tuple[Callable[[Draft], MeasureTiming | None], ...]:
        """What to try, in order, before settling for a draft that does not fit the bar."""
        if draft.is_guess:
            return (
                self._solve_runs_in_the_bar,
                self._solve_runs_in_a_double_bar,
                self._solve_held_frame,
                self._solve_runs_at_their_own_length,
            )
        is_overfull = draft.length > self._meter and not self._may_be_short
        if draft.length < self._meter or is_overfull:
            return self._solve_runs_in_the_bar, self._solve_hidden_triplet_bar
        return ()

    def _split_staves(self) -> None:
        by_staff: dict[int, list[Event]] = defaultdict(list)
        for event in self._events:
            by_staff[event.staff].append(event)
        for staff, events in by_staff.items():
            if len(events) == 1 and events[0].fills_measure:
                self._full_rests.append(events[0])
            else:
                self._staves[staff] = [event for event in events if not event.fills_measure]

    def _draft(self) -> Draft:
        length = self._bar_length()
        times, unsolved = self._time_staves(length)
        if unsolved:
            pending = [event for staff in unsolved for event in self._staves[staff]]
            anchors = anchors_of(self._events, times.starts)
            walked, is_guess = walk_columns(pending, length, self._written, anchors, self._space)
            times = times.replaced_by(walked)
            if is_guess:
                blocks = self._solve_blocks()
                if blocks is None:
                    return Draft(self._steadied(times, length), length, is_guess=True)
                times, length = blocks.times, blocks.length
        if self._keeps_written(times):
            return Draft(times, length)
        blocks = self._solve_blocks()
        if blocks is not None and blocks.length == length and self._keeps_written(blocks.times):
            return blocks
        return Draft(self._steadied(times, length), length)

    def _bar_length(self) -> Fraction:
        totals: set[Fraction] = set()
        for events in self._staves.values():
            if not events:
                continue
            if solve_one_voice(events, self._meter, self._written, self._space) is not None:
                return self._meter
            columns = group_columns(events, self._space)
            if any(len({event.duration for event in column.events}) > 1 for column in columns):
                return self._meter
            totals.add(sum((column.events[0].duration for column in columns), Fraction(0)))
        if len(totals) != 1:
            return self._meter
        total = totals.pop()
        return total if total < self._meter or len(self._staves) > 1 else self._meter

    def _time_staves(self, length: Fraction) -> tuple[EventTimes, list[int]]:
        """Time each staff by itself, then use the timed staves to help with the others."""
        times = self._full_rest_times(length)
        unsolved: list[int] = []
        for staff, events in sorted(self._staves.items()):
            solved = solve_one_voice(events, length, self._written, self._space) or solve_two_voices(
                events,
                length,
                self._written,
                self._space,
            )
            if solved is None:
                unsolved.append(staff)
            else:
                times = times.replaced_by(solved)

        anchors = anchors_of(self._events, times.starts)
        for staff in list(unsolved):
            events = self._staves[staff]
            solved = solve_unmarked_triplets(events, length, self._written, anchors, self._space)
            if solved is not None:
                unsolved.remove(staff)
                times = times.replaced_by(solved)
        if not unsolved:
            return times, unsolved

        events = self._staff_events()
        lengths = self._written.labelled(events)
        crossing = solve_crossing_voices(events, length, lengths, self._space)
        if crossing is not None:
            return times.replaced_by(EventTimes(*crossing)), []

        for staff in list(unsolved):
            events = self._staves[staff]
            timed = [
                (event, times.starts[id(event)])
                for event in self._events
                if id(event) in times.starts
            ]
            lengths = self._written.labelled(events)
            starts = place_around_hidden_rests(events, length, lengths, timed, self._space)
            if starts is not None:
                unsolved.remove(staff)
                times = times.replaced_by(EventTimes(starts, lengths))
        return times, unsolved

    def _solve_blocks(self) -> Draft | None:
        staves = list(self._staves.values())
        solution = solve_beam_blocks(staves, self._meter, self._written, self._space)
        if solution is None:
            return None
        times, length = solution
        return Draft(self._full_rest_times(length).replaced_by(times), length)

    def _steadied(self, times: EventTimes, length: Fraction) -> EventTimes:
        staves = list(self._staves.values())
        steady = follow_steady_voice(staves, length, times, self._written, self._space)
        return times if steady is None else times.replaced_by(steady)

    def _solve_runs_in_the_bar(self, _draft: Draft) -> MeasureTiming | None:
        return self._solve_runs(self._meter)

    def _solve_runs_in_a_double_bar(self, _draft: Draft) -> MeasureTiming | None:
        return self._solve_runs(2 * self._meter)

    def _solve_runs_at_their_own_length(self, _draft: Draft) -> MeasureTiming | None:
        timing = self._solve_runs(None)
        is_barely_longer = timing is not None and 1 < timing.length / self._meter < CLEARLY_LONGER
        return None if is_barely_longer else timing

    def _solve_runs(self, length: Fraction | None) -> MeasureTiming | None:
        lengths = self._written.labelled(self._events)
        runs = RunTimer(self._events, lengths, self._space).solve(length)
        if runs is None:
            return None
        times = EventTimes(runs.starts, runs.durations)
        warnings = () if self._is_free else self._warnings_for(runs.length, runs.has_guessed_start)
        return self._timing(times, runs.length, warnings)

    def _solve_held_frame(self, _draft: Draft) -> MeasureTiming | None:
        events = [event for event in self._events if not event.fills_measure]
        lengths = self._written.labelled(events)
        spread = spread_under_held_notes(events, lengths, self._meter, self._space)
        return None if spread is None else self._timing(EventTimes(*spread), self._meter)

    def _solve_hidden_triplet_bar(self, draft: Draft) -> MeasureTiming | None:
        if not is_hidden_triplet_bar(self._events, draft.length, self._meter):
            return None
        return MeasureTiming(
            {key: start * TRIPLET for key, start in draft.times.starts.items()},
            {key: duration * TRIPLET for key, duration in draft.times.durations.items()},
            self._meter,
            (),
        )

    def _timing(
        self,
        times: EventTimes,
        length: Fraction,
        warnings: tuple[str, ...] = (),
    ) -> MeasureTiming:
        complete = times.replaced_by(self._full_rest_times(length))
        return MeasureTiming(complete.starts, complete.durations, length, warnings)

    def _finish(self, draft: Draft) -> MeasureTiming:
        return MeasureTiming(
            draft.times.starts,
            draft.times.durations,
            draft.length,
            self._warnings_for(draft.length, draft.is_guess),
        )

    def _warnings_for(self, length: Fraction, is_guess: bool) -> tuple[str, ...]:
        warnings = [BEST_GUESS] if is_guess else []
        is_printed_length = not is_guess and self._staves_agree(length)
        if length != self._meter and not self._may_be_short and not is_printed_length:
            warnings.append(
                f"lasts {float(length):g} beats "
                f"but the time signature allows {float(self._meter):g}"
            )
        return tuple(warnings)

    def _staves_agree(self, length: Fraction) -> bool:
        """Every staff adds up to the same odd length, so the bar is printed that way."""
        staves = [events for events in self._staves.values() if events]
        return len(staves) > 1 and all(self._fills(events, length) for events in staves)

    def _fills(self, events: Sequence[Event], length: Fraction) -> bool:
        lengths = self._written.labelled(events)
        return solve_one_voice(events, length, self._written, self._space) is not None or any(
            complete_voices(events, direction, lengths, length, self._space)
            for direction in (StemDirection.UP, StemDirection.DOWN)
        )

    def _full_rest_times(self, length: Fraction) -> EventTimes:
        return EventTimes(
            {id(rest): Fraction(0) for rest in self._full_rests},
            {id(rest): length for rest in self._full_rests},
        )

    def _keeps_written(self, times: EventTimes) -> bool:
        return self._written.are_kept_by(times.durations, self._events)

    def _staff_events(self) -> list[Event]:
        return [event for events in self._staves.values() for event in events]
