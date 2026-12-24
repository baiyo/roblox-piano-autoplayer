#stellovate

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from fractions import Fraction

from roblox_piano.recognition.beam_groups import beam_groups
from roblox_piano.recognition.cadenza import release_cadenza
from roblox_piano.recognition.notation import (
    Accidental,
    Event,
    Mark,
    Measure,
    NavigationKind,
    PlacedHead,
    SystemNotation,
    Tremolo,
    Volta,
)
from roblox_piano.recognition.pitch import StaffPitchReader, attach_accidentals
from roblox_piano.recognition.rhythm import MeasureTimer, MeasureTiming

GRACE_LENGTH = Fraction(1, 8)
PIANO_STAVES = 2


def _key_accidentals(
    key: dict[int, int],
    used: list[Accidental],
    count: int,
) -> list[Accidental]:
    return used[: len(used) - len(key) + count]


class MeasureReader:
    def __init__(self) -> None:
        self.measures: list[Measure] = []
        self.warnings: list[str] = []
        self._pitch_readers: dict[int, StaffPitchReader] = {}
        self._meter = Fraction(4)
        self._next_signs: frozenset[NavigationKind] = frozenset()
        self._open_volta: frozenset[int] = frozenset()

    def read_system(self, notation: SystemNotation) -> None:
        for text in notation.warnings:
            self.warnings.append(f"Near measure {len(self.measures) + 1}: {text}.")
        for staff in range(notation.staff_count):
            reader = self._pitch_readers.setdefault(staff, StaffPitchReader(staff))
            opening = notation.x0 + 6 * notation.space
            reader.begin_system(
                any(clef.staff == staff and clef.x < opening for clef in notation.clefs)
            )
        notation.voltas = self._continue_voltas(notation)
        left = notation.x0
        starts_repeat = False
        for barline in notation.barlines:
            events = [
                event
                for event in notation.events
                if left <= event.x + 0.5 * notation.space < barline.x
            ]
            self._read_measure(notation, events, left, barline.x, barline.ends_repeat, starts_repeat)
            starts_repeat = barline.starts_repeat
            left = barline.x

    def _continue_voltas(self, notation: SystemNotation) -> list[Volta]:
        voltas = [
            replace(volta, passes=volta.passes or self._open_volta) for volta in notation.voltas
        ]
        voltas = [volta for volta in voltas if volta.passes]
        reach = notation.x1 - 3 * notation.space
        last = max(voltas, key=lambda volta: volta.x1, default=None)
        self._open_volta = last.passes if last and last.x1 > reach else frozenset()
        return voltas

    def _read_measure(
        self,
        notation: SystemNotation,
        events: Sequence[Event],
        left: float,
        right: float,
        ends_repeat: bool,
        starts_repeat: bool,
    ) -> None:
        first_x = min((event.x for event in events), default=right)
        for signature in notation.time_signatures:
            if left <= signature.x < first_x:
                self._meter = signature.quarters
        accidentals = [
            accidental for accidental in notation.accidentals if left < accidental.box.x1 <= right
        ]
        remaining = self._read_key_change(notation, events, accidentals, left, first_x)
        heads = [head for event in events for head in event.heads]
        attach_accidentals(remaining, heads, notation.space)
        if not events:
            self._apply_clefs(notation, left, right)
            for reader in self._pitch_readers.values():
                reader.begin_measure()
            return
        number = len(self.measures) + 1
        is_free = release_cadenza(events, notation.space)
        timer = MeasureTimer(
            events,
            notation.tuplets,
            self._meter,
            notation.space,
            may_be_short=number == 1 or ends_repeat or starts_repeat,
            is_free=is_free,
        )
        timing = timer.solve()
        self.warnings.extend(f"Measure {number}: {text}." for text in timing.warnings)
        pitches = self._read_pitches(notation, events, left, right)
        measure = Measure(timing.length, starts_repeat=starts_repeat, ends_repeat=ends_repeat)
        measure.heads = self._place_heads(events, timing, pitches, notation.tremolos)
        measure.marks = self._place_marks(notation, events, timing, left, right)
        center = (max(left, first_x) + right) / 2
        for volta in notation.voltas:
            if volta.x0 <= center <= volta.x1:
                measure.passes = volta.passes
        measure.navigation = self._place_navigation(notation, left, right, first_x)
        self.measures.append(measure)

    def _read_key_change(
        self,
        notation: SystemNotation,
        events: Sequence[Event],
        accidentals: Sequence[Accidental],
        left: float,
        first_x: float,
    ) -> list[Accidental]:
        remaining = list(accidentals)
        for clef in notation.clefs:
            if left <= clef.x < first_x:
                self._pitch_readers[clef.staff].set_clef(clef)
        found: dict[int, tuple[dict[int, int], list[Accidental]]] = {}
        for staff in range(notation.staff_count):
            heads = [
                head for event in events if event.staff == staff for head in event.heads
            ]
            staff_start = min(
                (event.x for event in events if event.staff == staff and not event.fills_measure),
                default=first_x + 8 * notation.space,
            )
            leading = [
                accidental
                for accidental in accidentals
                if accidental.staff == staff and accidental.box.x0 < staff_start
            ]
            result = self._pitch_readers[staff].read_key(leading, heads, notation.space)
            if result is not None:
                found[staff] = result
        is_opening = left == notation.x0
        if is_opening and notation.staff_count == PIANO_STAVES:
            shortest = min((len(key) for key, _ in found.values()), default=0)
            if len(found) < PIANO_STAVES or shortest == 0:
                return remaining
            found = {
                staff: (dict(list(key.items())[:shortest]), _key_accidentals(key, used, shortest))
                for staff, (key, used) in found.items()
            }
        has_agreement = len(found) == notation.staff_count and (
            len({len(key) for key, _ in found.values()}) == 1
        )
        if not is_opening and not has_agreement:
            return remaining
        for staff, (key, used) in found.items():
            self._pitch_readers[staff].set_key(key)
            remaining = [accidental for accidental in remaining if accidental not in used]
        return remaining

    def _apply_clefs(self, notation: SystemNotation, left: float, right: float) -> None:
        for clef in notation.clefs:
            if left <= clef.x < right:
                self._pitch_readers[clef.staff].set_clef(clef)

    def _read_pitches(
        self,
        notation: SystemNotation,
        events: Sequence[Event],
        left: float,
        right: float,
    ) -> dict[int, int]:
        pitches: dict[int, int] = {}
        for staff in range(notation.staff_count):
            reader = self._pitch_readers[staff]
            reader.begin_measure()
            clefs = [
                clef for clef in notation.clefs if clef.staff == staff and left <= clef.x < right
            ]
            heads = sorted(
                {
                    id(head): head
                    for event in events
                    for head in event.heads
                    if head.staff == staff
                }.values(),
                key=lambda head: head.box.x0,
            )
            for head in heads:
                while clefs and clefs[0].x < head.box.x0:
                    reader.set_clef(clefs.pop(0))
                pitch = reader.pitch_of(head)
                pitches[id(head)] = pitch + sum(
                    shift.semitones
                    for shift in notation.octave_shifts
                    if shift.staff == staff
                    and shift.x0 - 0.3 * notation.space
                    <= head.box.center_x
                    <= shift.x1 + 0.3 * notation.space
                )
            for clef in clefs:
                reader.set_clef(clef)
        return pitches

    def _place_heads(
        self,
        events: Sequence[Event],
        timing: MeasureTiming,
        pitches: dict[int, int],
        tremolos: Sequence[Tremolo],
    ) -> list[PlacedHead]:
        placed: list[PlacedHead] = []
        alternating: set[int] = set()
        for tremolo in tremolos:
            pair = (tremolo.first, tremolo.second)
            if any(id(event) not in timing.starts for event in pair) or any(
                head.starts_tie or head.ends_tie for event in pair for head in event.heads
            ):
                continue
            alternating.update(id(event) for event in pair)
            first_start = timing.starts[id(tremolo.first)]
            end = timing.starts[id(tremolo.second)] + timing.durations[id(tremolo.second)]
            for index in range(int((end - first_start) / tremolo.unit)):
                placed.extend(
                    PlacedHead(
                        first_start + index * tremolo.unit,
                        tremolo.unit,
                        pitches[id(head)],
                        head,
                    )
                    for head in pair[index % 2].heads
                )
        for event in events:
            start = timing.starts.get(id(event))
            if start is None or id(event) in alternating:
                continue
            placed.extend(
                PlacedHead(start, timing.durations[id(event)], pitches[id(head)], head)
                for head in event.heads
                if not head.is_grace
            )
        placed.extend(self._place_grace_notes(events, timing, pitches))
        return placed

    def _place_grace_notes(
        self,
        events: Sequence[Event],
        timing: MeasureTiming,
        pitches: dict[int, int],
    ) -> list[PlacedHead]:
        placed: list[PlacedHead] = []
        graces = [event for event in events if event.is_grace]
        for event in graces:
            staves = {event.staff} | {
                other.staff
                for group in beam_groups(graces)
                if len({member.staff for member in group}) > 1
                for other in group
            }
            followers = [
                other
                for other in events
                if other.staff in staves and other.x > event.x and id(other) in timing.starts
            ]
            target = min(followers, key=lambda other: other.x, default=None)
            limit = target.x if target is not None else float("inf")
            target_time = timing.starts[id(target)] if target is not None else timing.length
            columns = sorted(
                {
                    other.x
                    for other in graces
                    if other.staff in staves and event.x <= other.x < limit
                }
            )
            start = target_time - GRACE_LENGTH * len(columns)
            placed.extend(
                PlacedHead(start, GRACE_LENGTH, pitches[id(head)], head) for head in event.heads
            )
        return placed

    def _place_marks(
        self,
        notation: SystemNotation,
        events: Sequence[Event],
        timing: MeasureTiming,
        left: float,
        right: float,
    ) -> list[tuple[Fraction, Mark]]:
        placed: list[tuple[Fraction, Mark]] = []
        opening = left if left != notation.x0 else float("-inf")
        timed = [event for event in events if id(event) in timing.starts]
        for mark in notation.marks:
            if not opening <= mark.x < right:
                continue
            offset = min(
                (
                    timing.starts[id(event)]
                    for event in timed
                    if event.x >= mark.x - 2 * notation.space
                ),
                default=timing.length,
            )
            placed.append((offset, mark))
        return placed

    def _place_navigation(
        self,
        notation: SystemNotation,
        left: float,
        right: float,
        first_x: float,
    ) -> frozenset[NavigationKind]:
        """Words count at the end of their bar. A sign counts at the nearest bar start."""
        reach = 3 * notation.space
        opening = left - reach if left != notation.x0 else float("-inf")
        closing = right - reach if right != notation.barlines[-1].x else float("inf")
        kinds = set(self._next_signs)
        later: set[NavigationKind] = set()
        for mark in notation.navigation:
            if mark.kind not in (NavigationKind.SEGNO, NavigationKind.CODA):
                end = min(mark.box.x1 - notation.space, notation.barlines[-1].x - notation.space)
                if left <= end < right:
                    kinds.add(mark.kind)
            elif opening <= mark.box.center_x < closing:
                is_at_start = mark.box.x0 < max(left, first_x) + reach
                (kinds if is_at_start else later).add(mark.kind)
        self._next_signs = frozenset(later)
        return frozenset(kinds)
