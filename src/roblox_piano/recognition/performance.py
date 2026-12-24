#stellovate

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction

from roblox_piano.recognition.notation import Mark, MarkKind, Measure, NoteHead
from roblox_piano.score.model import Note, Score, TempoChange

DEFAULT_BPM = 120.0
FINAL_SLOWDOWN = 0.7
FINAL_SPEEDUP = 1.25
LONGEST_TEMPO_RAMP = Fraction(8)
RAMP_STEP = Fraction(1, 2)
LONGEST_PLAYTHROUGH = 5000


@dataclass
class SoundingNote:
    start: Fraction
    duration: Fraction
    midi_pitch: int
    head: NoteHead
    awaits_tie: bool


def perform(title: str, measures: Sequence[Measure], warnings: Sequence[str]) -> Score:
    order = _playing_order(measures)
    messages = list(warnings)
    sounding: list[SoundingNote] = []
    marks: list[tuple[Fraction, Mark]] = []
    measure_starts: list[float] = []
    time = Fraction(0)
    for index in order:
        measure = measures[index]
        measure_starts.append(float(time))
        _add_measure(measure, time, sounding)
        marks.extend((time + offset, mark) for offset, mark in measure.marks)
        time += measure.length
    if not any(mark.kind is MarkKind.TEMPO for _, mark in marks):
        messages.append(f"No tempo mark was found, so {DEFAULT_BPM:g} BPM is used.")
    longest: dict[tuple[Fraction, int], tuple[Fraction, int]] = {}
    for note in sounding:
        key = (max(note.start, Fraction(0)), note.midi_pitch)
        previous = longest.get(key)
        if previous is None or note.duration > previous[0]:
            longest[key] = (note.duration, note.head.staff)
    notes = sorted(
        Note(float(start), pitch, float(duration), staff)
        for (start, pitch), (duration, staff) in longest.items()
    )
    return Score(
        title,
        tuple(notes),
        tuple(_tempo_changes(marks, time)),
        tuple(measure_starts),
        tuple(messages),
    )


def _add_measure(measure: Measure, time: Fraction, sounding: list[SoundingNote]) -> None:
    for placed in sorted(measure.heads, key=lambda item: item.offset):
        start = time + placed.offset
        head = placed.head
        tied = _tied_predecessor(head, start, sounding) if head.ends_tie else None
        if tied is not None:
            tied.duration += placed.duration
            tied.awaits_tie = head.starts_tie
            continue
        sounding.append(
            SoundingNote(start, placed.duration, placed.midi_pitch, head, head.starts_tie)
        )


def _tied_predecessor(
    head: NoteHead,
    start: Fraction,
    sounding: Sequence[SoundingNote],
) -> SoundingNote | None:
    for note in reversed(sounding):
        if (
            note.awaits_tie
            and note.head.staff == head.staff
            and note.head.position == head.position
            and note.start + note.duration == start
        ):
            return note
    return None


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
    changes[Fraction(0)] = steady_bpm
    current = steady_bpm
    for index, (time, mark) in enumerate(ordered):
        if mark.kind is MarkKind.TEMPO and mark.quarter_bpm is not None:
            steady_bpm = current = mark.quarter_bpm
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
