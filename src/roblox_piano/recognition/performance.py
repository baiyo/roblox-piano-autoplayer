#stellovate

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction

from roblox_piano.recognition.loudness import LoudnessCurve
from roblox_piano.recognition.notation import Mark, MarkKind, Measure, NoteHead
from roblox_piano.recognition.swing import SwingFeel
from roblox_piano.score.model import Note, PedalSpan, Score, TempoChange

DEFAULT_BPM = 120.0
FINAL_SLOWDOWN = 0.7
FINAL_SPEEDUP = 1.25
LONGEST_TEMPO_RAMP = Fraction(8)
RAMP_STEP = Fraction(1, 2)
LONGEST_PLAYTHROUGH = 5000
FERMATA_STRETCH = 1.75
STACCATO_LENGTH = Fraction(1, 2)
ARPEGGIO_SECONDS_PER_NOTE = 0.04
LARGEST_ARPEGGIO_SHARE = Fraction(1, 2)
TRILL_SECONDS_PER_NOTE = 0.085
TRILL_STEPS = (Fraction(1, 2), Fraction(1, 4), Fraction(1, 8), Fraction(1, 16))
BEAT_RESOLUTION = 960
PEDAL_CARRY_REACH = Fraction(1)
LARGEST_TIE_GAP = Fraction(1, 2)
WHOLE_MEASURE_KINDS = frozenset({MarkKind.SWING, MarkKind.STRAIGHT})
TEMPO_KINDS = frozenset(
    {
        MarkKind.TEMPO,
        MarkKind.SLOW_DOWN,
        MarkKind.SPEED_UP,
        MarkKind.RESTORE,
        MarkKind.FIRST_TEMPO,
    }
)


@dataclass
class SoundingNote:
    start: Fraction
    duration: Fraction
    midi_pitch: int
    head: NoteHead
    awaits_tie: bool
    is_slurred: bool
    repeat_index: int

    @property
    def end(self) -> Fraction:
        return self.start + self.duration


def perform(title: str, measures: Sequence[Measure], warnings: Sequence[str]) -> Score:
    order = _playing_order(measures)
    messages = list(warnings)
    sounding: list[SoundingNote] = []
    marks: list[tuple[Fraction, Mark]] = []
    measure_starts: list[Fraction] = []
    time = Fraction(0)
    for repeat_index, index in enumerate(order):
        measure = measures[index]
        measure_starts.append(time)
        _add_measure(measure, time, repeat_index, sounding)
        marks.extend(
            (time if mark.kind in WHOLE_MEASURE_KINDS else time + offset, mark)
            for offset, mark in measure.marks
        )
        time += measure.length
    if not any(mark.kind is MarkKind.TEMPO for _, mark in marks):
        messages.append(f"No tempo mark was found, so {DEFAULT_BPM:g} BPM is used.")
    measure_ends = [*measure_starts[1:], time]
    _apply_swing(sounding, marks, measure_ends)
    sounding = _without_doubles(sounding)
    tempo_marks = [item for item in marks if item[1].kind in TEMPO_KINDS]
    tempo_changes = _with_holds(
        _tempo_changes(tempo_marks, time),
        _held_spans(marks, sounding, measure_ends),
    )
    return Score(
        title,
        tuple(_shape_notes(sounding, marks, tempo_changes)),
        tuple(tempo_changes),
        tuple(float(start) for start in measure_starts),
        tuple(messages),
        tuple(_pedal_spans(marks, time)),
    )


def _add_measure(
    measure: Measure,
    time: Fraction,
    repeat_index: int,
    sounding: list[SoundingNote],
) -> None:
    for placed in sorted(measure.heads, key=lambda item: item.offset):
        start = time + placed.offset
        head = placed.head
        tied = _tied_predecessor(head, start, sounding) if head.ends_tie else None
        if tied is not None:
            tied.duration = start + placed.duration - tied.start
            tied.awaits_tie = head.starts_tie
            tied.is_slurred = head.is_slurred
            continue
        sounding.append(
            SoundingNote(
                start,
                placed.duration,
                placed.midi_pitch,
                head,
                head.starts_tie,
                head.is_slurred,
                repeat_index,
            )
        )


def _apply_swing(
    sounding: Sequence[SoundingNote],
    marks: Sequence[tuple[Fraction, Mark]],
    measure_ends: Sequence[Fraction],
) -> None:
    feel = SwingFeel(
        marks,
        measure_ends,
        (note.start for note in sounding if not note.head.is_grace),
    )
    for note in sounding:
        if not note.head.is_grace:
            end = feel.move(note.end)
            note.start = feel.move(note.start)
            note.duration = end - note.start


def _without_doubles(sounding: Sequence[SoundingNote]) -> list[SoundingNote]:
    longest: dict[tuple[Fraction, int], SoundingNote] = {}
    for note in sounding:
        note.start = max(note.start, Fraction(0))
        key = (note.start, note.midi_pitch)
        previous = longest.get(key)
        if previous is None or note.duration > previous.duration:
            longest[key] = note
    return sorted(longest.values(), key=lambda note: (note.start, note.midi_pitch))


def _held_spans(
    marks: Sequence[tuple[Fraction, Mark]],
    sounding: Sequence[SoundingNote],
    measure_ends: Sequence[Fraction],
) -> list[tuple[Fraction, Fraction]]:
    onsets = sorted({note.start for note in sounding if not note.head.is_grace})
    spans: list[tuple[Fraction, Fraction]] = []
    for time in sorted({time for time, mark in marks if mark.kind is MarkKind.HOLD}):
        measure_end = next((end for end in measure_ends if end > time), time)
        following = next((onset for onset in onsets if onset > time), measure_end)
        end = min(following, measure_end)
        if end > time:
            spans.append((time, end))
    return spans


def _with_holds(
    changes: Sequence[TempoChange],
    spans: Sequence[tuple[Fraction, Fraction]],
) -> list[TempoChange]:
    held = list(changes)
    for start, end in spans:
        first, last = float(start), float(end)
        inside = [
            TempoChange(change.start_beat, change.quarter_bpm / FERMATA_STRETCH)
            for change in held
            if first < change.start_beat < last
        ]
        opening = TempoChange(first, _bpm_at(held, first) / FERMATA_STRETCH)
        closing = TempoChange(last, _bpm_at(held, last))
        outside = [change for change in held if not first <= change.start_beat <= last]
        held = sorted([*outside, opening, *inside, closing])
    return held


def _bpm_at(changes: Sequence[TempoChange], beat: float) -> float:
    current = changes[0].quarter_bpm
    for change in changes:
        if change.start_beat > beat:
            break
        current = change.quarter_bpm
    return current


def _shape_notes(
    sounding: Sequence[SoundingNote],
    marks: Sequence[tuple[Fraction, Mark]],
    tempo_changes: Sequence[TempoChange],
) -> list[Note]:
    curves = {
        staff: LoudnessCurve(marks, staff) for staff in {note.head.staff for note in sounding}
    }
    delays = _arpeggio_delays(sounding, tempo_changes)
    notes: list[Note] = []
    for note in sounding:
        head = note.head
        delay = delays.get(id(note), Fraction(0))
        loudness = curves[head.staff].level_at(note.start, head.is_accented)
        start = note.start + delay
        duration = note.duration - delay
        if head.is_staccato:
            duration *= STACCATO_LENGTH
        pitches = [(start, note.midi_pitch, duration)]
        if head.has_trill and head.trill_semitones > 0:
            pitches = _trill(note, _bpm_at(tempo_changes, float(note.start)))
        notes.extend(
            Note(float(begin), pitch, float(length), head.staff, loudness, note.is_slurred)
            for begin, pitch, length in pitches
        )
    return sorted(notes)


def _arpeggio_delays(
    sounding: Sequence[SoundingNote],
    tempo_changes: Sequence[TempoChange],
) -> dict[int, Fraction]:
    chords: defaultdict[tuple[Fraction, int, int], list[SoundingNote]] = defaultdict(list)
    for note in sounding:
        if note.head.arpeggio is not None:
            chords[(note.start, note.repeat_index, note.head.arpeggio)].append(note)
    delays: dict[int, Fraction] = {}
    for (start, _, _), chord in chords.items():
        beats = ARPEGGIO_SECONDS_PER_NOTE * _bpm_at(tempo_changes, float(start)) / 60
        shortest = min(note.duration for note in chord)
        step = min(
            Fraction(round(beats * BEAT_RESOLUTION), BEAT_RESOLUTION),
            shortest * LARGEST_ARPEGGIO_SHARE / len(chord),
        )
        for index, note in enumerate(sorted(chord, key=lambda item: item.midi_pitch)):
            delays[id(note)] = index * step
    return delays


def _trill(note: SoundingNote, bpm: float) -> list[tuple[Fraction, int, Fraction]]:
    step = min(
        TRILL_STEPS,
        key=lambda length: abs(float(length) * 60 / bpm - TRILL_SECONDS_PER_NOTE),
    )
    count = max(int(note.duration / step), 1)
    length = note.duration / count
    upper = note.midi_pitch + note.head.trill_semitones
    return [
        (note.start + index * length, upper if index % 2 else note.midi_pitch, length)
        for index in range(count)
    ]


def _pedal_spans(marks: Sequence[tuple[Fraction, Mark]], end: Fraction) -> list[PedalSpan]:
    order = {MarkKind.PEDAL_UP: 0, MarkKind.PEDAL_CONTINUES: 0, MarkKind.PEDAL_DOWN: 1}
    pedals = sorted(
        ((time, mark.kind) for time, mark in marks if mark.kind in order),
        key=lambda item: (item[0], order[item[1]]),
    )
    spans: list[PedalSpan] = []
    pressed_at: Fraction | None = None
    for index, (time, kind) in enumerate(pedals):
        if kind is MarkKind.PEDAL_CONTINUES and _is_pressed_again(pedals[index + 1 :], time):
            continue
        if pressed_at is not None and (kind is not MarkKind.PEDAL_DOWN or time > pressed_at):
            is_carried_on = kind is MarkKind.PEDAL_DOWN and _was_carried(pedals[:index], time)
            if is_carried_on:
                continue
            if time > pressed_at:
                spans.append(PedalSpan(float(pressed_at), float(time)))
            pressed_at = None
        if kind is MarkKind.PEDAL_DOWN:
            pressed_at = time
    if pressed_at is not None and end > pressed_at:
        spans.append(PedalSpan(float(pressed_at), float(end)))
    return spans


def _is_pressed_again(following: Sequence[tuple[Fraction, MarkKind]], time: Fraction) -> bool:
    return any(
        kind is MarkKind.PEDAL_DOWN and later - time <= PEDAL_CARRY_REACH
        for later, kind in following[:2]
    )


def _was_carried(previous: Sequence[tuple[Fraction, MarkKind]], time: Fraction) -> bool:
    return bool(previous) and (
        previous[-1][1] is MarkKind.PEDAL_CONTINUES and time - previous[-1][0] <= PEDAL_CARRY_REACH
    )


def _tied_predecessor(
    head: NoteHead,
    start: Fraction,
    sounding: Sequence[SoundingNote],
) -> SoundingNote | None:
    waiting = [
        note
        for note in reversed(sounding)
        if note.awaits_tie
        and note.head.staff == head.staff
        and note.head.position == head.position
        and start - LARGEST_TIE_GAP <= note.end <= start
    ]
    return max(waiting, key=lambda note: note.end, default=None)


def _playing_order(measures: Sequence[Measure]) -> list[int]:
    order: list[int] = []
    index = 0
    section_start = 0
    current_pass = 1
    finished: set[int] = set()
    while index < len(measures) and len(order) < LONGEST_PLAYTHROUGH:
        measure = measures[index]
        if measure.starts_repeat and index != section_start:
            section_start = index
            current_pass = 1
        elif not measure.passes and index > 0 and index - 1 in finished:
            section_start = index
            current_pass = 1
        if measure.passes and current_pass not in measure.passes:
            index += 1
            continue
        order.append(index)
        if measure.ends_repeat and index not in finished:
            total_passes = max(measure.passes, default=1) + 1
            if current_pass < total_passes:
                current_pass += 1
                if current_pass == total_passes:
                    finished.add(index)
                index = section_start
                continue
        index += 1
    return order


def _tempo_changes(marks: Sequence[tuple[Fraction, Mark]], end: Fraction) -> list[TempoChange]:
    ordered = sorted(marks, key=lambda item: (item[0], item[1].kind is not MarkKind.RESTORE))
    changes: dict[Fraction, float] = {}
    steady_bpm = next(
        (
            mark.quarter_bpm
            for _, mark in ordered
            if mark.kind is MarkKind.TEMPO and mark.quarter_bpm is not None
        ),
        DEFAULT_BPM,
    )
    first_bpm = steady_bpm
    changes[Fraction(0)] = first_bpm
    current = steady_bpm
    for index, (time, mark) in enumerate(ordered):
        if mark.kind is MarkKind.TEMPO and mark.quarter_bpm is not None:
            steady_bpm = current = mark.quarter_bpm
            changes[time] = current
        elif mark.kind is MarkKind.FIRST_TEMPO:
            steady_bpm = current = first_bpm
            changes[time] = current
        elif mark.kind is MarkKind.RESTORE:
            current = steady_bpm
            changes[time] = current
        else:
            following = next((later for later, _ in ordered[index + 1 :] if later > time), end)
            target = current * (
                FINAL_SLOWDOWN if mark.kind is MarkKind.SLOW_DOWN else FINAL_SPEEDUP
            )
            span = min(following - time, LONGEST_TEMPO_RAMP)
            steps = max(int(span / RAMP_STEP), 1)
            for step in range(steps):
                ratio = (step + 1) / steps
                changes[time + step * RAMP_STEP] = round(current + (target - current) * ratio, 3)
            current = target
    return [TempoChange(float(time), bpm) for time, bpm in sorted(changes.items())]
