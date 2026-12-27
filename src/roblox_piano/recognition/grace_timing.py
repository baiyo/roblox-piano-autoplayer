#stellovate

from __future__ import annotations

from bisect import bisect_left
from collections import defaultdict
from collections.abc import Sequence
from fractions import Fraction

from roblox_piano.recognition.held_tempo import bpm_at, to_beats
from roblox_piano.recognition.sounding_note import SoundingNote
from roblox_piano.score.model import TempoChange

GRACE_SECONDS = 0.08
FASTEST_SECONDS = 0.05
LARGEST_GAP_SHARE = Fraction(1, 2)
CROWDED_GAP_SHARE = Fraction(4, 5)

HALF = Fraction(1, 2)
TWO_THIRDS = Fraction(2, 3)

Landing = tuple[int, Fraction]


def leaning_length(grace_length: Fraction, main_length: Fraction) -> Fraction:
    """A lone grace note without a slash takes half of its main note, or two thirds if dotted.

    One with two or more flags is only quick, so it takes nothing.
    """
    if grace_length < HALF:
        return Fraction(0)
    count = main_length.numerator
    while count % 2 == 0:
        count //= 2
    return main_length * (TWO_THIRDS if count == 3 else HALF)


def place_graces(
    graces: Sequence[SoundingNote],
    main_notes: Sequence[SoundingNote],
    tempo_changes: Sequence[TempoChange],
) -> dict[Landing, Fraction]:
    """Give grace notes their real times.

    Returns when each row of grace notes starts, by its staff and the time that it leads to.
    """
    onsets: defaultdict[int, set[Fraction]] = defaultdict(set)
    for note in main_notes:
        onsets[note.head.staff].add(note.start)
    sorted_onsets = {staff: sorted(times) for staff, times in onsets.items()}

    rows: defaultdict[Landing, list[SoundingNote]] = defaultdict(list)
    for note in graces:
        if note.grace is not None:
            rows[note.grace.staff, note.start].append(note)

    row_starts: dict[Landing, Fraction] = {}
    for (staff, target), row in rows.items():
        decorated = _decorated_by(row, main_notes, target)
        leaning = _leaning_length(row, decorated)
        if leaning > 0:
            _play_on_the_beat(row, decorated, target, leaning)
            continue
        steps = len(_columns(row))
        bpm = bpm_at(tempo_changes, float(target) - 1e-6)
        length = steps * to_beats(GRACE_SECONDS, bpm)
        if target == 0:
            shortest = min((note.duration for note in decorated), default=length)
            length = min(length, shortest * LARGEST_GAP_SHARE)
            _play_on_the_beat(row, decorated, target, length)
            continue
        staves = {staff, *(note.head.staff for note in row)}
        previous = max(_onset_before(sorted_onsets.get(item, []), target) for item in staves)
        gap = target - previous
        fastest = min(steps * to_beats(FASTEST_SECONDS, bpm), gap * CROWDED_GAP_SHARE)
        length = max(min(length, gap * LARGEST_GAP_SHARE), fastest)
        _spread(row, target - length, target)
        for item in staves:
            row_starts[item, target] = target - length
    return row_starts


def _columns(row: Sequence[SoundingNote]) -> list[tuple[int, int]]:
    return sorted({_column_of(note) for note in row})


def _column_of(note: SoundingNote) -> tuple[int, int]:
    """Grace notes at the end of one bar come before the ones that open the next bar."""
    return note.repeat_index, -note.grace.steps_before if note.grace is not None else 0


def _onset_before(onsets: Sequence[Fraction], time: Fraction) -> Fraction:
    index = bisect_left(onsets, time)
    return onsets[index - 1] if index > 0 else Fraction(0)


def _decorated_by(
    row: Sequence[SoundingNote],
    main_notes: Sequence[SoundingNote],
    target: Fraction,
) -> list[SoundingNote]:
    heads = {id(head) for note in row if note.grace is not None for head in note.grace.decorated}
    return [
        note
        for note in main_notes
        if note.start == target and any(id(head) in heads for head in note.heads)
    ]


def _leaning_length(row: Sequence[SoundingNote], decorated: Sequence[SoundingNote]) -> Fraction:
    if not decorated or len(_columns(row)) > 1:
        return Fraction(0)
    return min(note.grace.leaning_length for note in row if note.grace is not None)


def _play_on_the_beat(
    row: Sequence[SoundingNote],
    decorated: Sequence[SoundingNote],
    target: Fraction,
    length: Fraction,
) -> None:
    _spread(row, target, target + length)
    for note in decorated:
        note.move_start(target + length)


def _spread(row: Sequence[SoundingNote], start: Fraction, end: Fraction) -> None:
    """A grace note that is tied to its main note keeps sounding with it."""
    columns = _columns(row)
    step = (end - start) / len(columns)
    for note in row:
        is_tied_on = note.duration > 0
        note_start = start + columns.index(_column_of(note)) * step
        note.duration = note.end - note_start if is_tied_on else step
        note.start = note_start
