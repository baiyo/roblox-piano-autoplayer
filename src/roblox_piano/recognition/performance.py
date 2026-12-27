#stellovate

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from fractions import Fraction

from roblox_piano.recognition.grace_timing import place_graces
from roblox_piano.recognition.held_tempo import held_spans, pause_times, with_holds, with_pauses
from roblox_piano.recognition.loudness import WrittenLoudness
from roblox_piano.recognition.notation import Mark, MarkKind, Measure
from roblox_piano.recognition.note_shapes import NoteShaper
from roblox_piano.recognition.playing_order import playing_order
from roblox_piano.recognition.sounding_note import SoundingNote, add_measure, without_doubles
from roblox_piano.recognition.swing import SwingFeel, is_swung
from roblox_piano.recognition.tempo_curve import DEFAULT_BPM, find_opening_bpm, played_tempo
from roblox_piano.recognition.tempo_guess import fastest_playable_bpm
from roblox_piano.recognition.written_line import TimedMark, WrittenBar, line_of_each_bar
from roblox_piano.score.model import PedalSpan, Score

PEDAL_CARRY_REACH = Fraction(1)
WHOLE_MEASURE_KINDS = frozenset({MarkKind.SWING, MarkKind.STRAIGHT})


def perform(title: str, measures: Sequence[Measure], warnings: Sequence[str]) -> Score:
    """Turn what is written on the page into the notes and the tempo that are played."""
    order = playing_order(measures)
    messages = list(warnings)
    sounding: list[SoundingNote] = []
    measure_starts: list[Fraction] = []
    time = Fraction(0)
    for repeat_index, index in enumerate(order):
        measure_starts.append(time)
        add_measure(measures[index], time, repeat_index, sounding)
        time += measures[index].length
    measure_ends = [*measure_starts[1:], time]

    bpm_limit = fastest_playable_bpm(float(note.start) for note in sounding)
    if any(_is_too_fast(mark, bpm_limit) for index in order for _, mark in measures[index].marks):
        messages.append(f"The runs are too fast for that estimate, so {bpm_limit} BPM is used.")
    bars = [WrittenBar(measure.length, _playable_marks(measure, bpm_limit)) for measure in measures]
    opening_bpm = find_opening_bpm(order, bars)
    if opening_bpm is None:
        opening_bpm = DEFAULT_BPM
        messages.append(f"No tempo mark was found, so {DEFAULT_BPM:g} BPM is used.")

    lines = line_of_each_bar(order, bars)
    marks = [
        (start + offset, mark)
        for start, index in zip(measure_starts, order)
        for offset, mark in bars[index].marks
    ]
    swung_bars = [is_swung(lines[index], index) for index in order]
    _apply_swing(sounding, swung_bars, measure_ends)
    graces = [note for note in sounding if note.grace is not None]
    main_notes = without_doubles(note for note in sounding if note.grace is None)
    onsets = {note.start for note in main_notes}
    pauses = pause_times(marks)
    tempo_changes = with_pauses(
        with_holds(
            played_tempo(order, bars, lines, opening_bpm),
            held_spans(marks, onsets, measure_ends),
        ),
        pauses,
    )
    grace_starts = place_graces(graces, main_notes, tempo_changes)
    played = without_doubles([*main_notes, *graces])
    loudness = _loudness_of(played, WrittenLoudness(lines), order, measure_starts)
    shaper = NoteShaper(tempo_changes, grace_starts, frozenset(pauses), _pitches(measures))
    return Score(
        title,
        tuple(shaper.shape(played, loudness)),
        tuple(tempo_changes),
        tuple(float(start) for start in measure_starts),
        tuple(messages),
        tuple(_pedal_spans(marks, time)),
    )


def _pitches(measures: Sequence[Measure]) -> dict[int, int]:
    return {id(placed.head): placed.midi_pitch for measure in measures for placed in measure.heads}


def _loudness_of(
    notes: Sequence[SoundingNote],
    written_loudness: WrittenLoudness,
    order: Sequence[int],
    measure_starts: Sequence[Fraction],
) -> list[int]:
    return [
        max(
            written_loudness.level_at(
                order[note.repeat_index],
                note.written_start - measure_starts[note.repeat_index],
                head,
            )
            for head in note.heads
        )
        for note in notes
    ]


def _playable_marks(measure: Measure, bpm_limit: int | None) -> list[TimedMark]:
    return [
        (
            Fraction(0) if mark.kind in WHOLE_MEASURE_KINDS else offset,
            replace(mark, quarter_bpm=bpm_limit) if _is_too_fast(mark, bpm_limit) else mark,
        )
        for offset, mark in measure.marks
    ]


def _is_too_fast(mark: Mark, bpm_limit: int | None) -> bool:
    return (
        mark.is_estimated
        and mark.quarter_bpm is not None
        and bpm_limit is not None
        and mark.quarter_bpm > bpm_limit
    )


def _apply_swing(
    sounding: Sequence[SoundingNote],
    swung_bars: Sequence[bool],
    measure_ends: Sequence[Fraction],
) -> None:
    feel = SwingFeel(swung_bars, measure_ends, (note.start for note in sounding))
    for note in sounding:
        end = feel.move(note.end)
        note.start = feel.move(note.start)
        note.last_length += end - note.start - note.duration
        note.duration = end - note.start


def _pedal_spans(marks: Sequence[TimedMark], end: Fraction) -> list[PedalSpan]:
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
