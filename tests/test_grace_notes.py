#stellovate

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction

import pytest

from roblox_piano.recognition.geometry import Box
from roblox_piano.recognition.grace_timing import leaning_length
from roblox_piano.recognition.notation import (
    GracePlace,
    Mark,
    MarkKind,
    Measure,
    NoteHead,
    PlacedHead,
)
from roblox_piano.recognition.performance import perform
from roblox_piano.score.model import Note


def _head(is_grace: bool = False, staff: int = 0) -> NoteHead:
    return NoteHead(Box(0.0, 0.0, 1.0, 1.0), staff, 0, Fraction(1), is_grace)


def _main(offset: float, pitch: int, duration: float = 1.0, staff: int = 0) -> PlacedHead:
    return PlacedHead(Fraction(offset), Fraction(duration), pitch, _head(staff=staff))


def _graces(
    main: PlacedHead, pitches: Sequence[int], leaning: Fraction = Fraction(0)
) -> list[PlacedHead]:
    return [
        PlacedHead(
            main.offset,
            Fraction(0),
            pitch,
            _head(is_grace=True),
            GracePlace(len(pitches) - index, 0, (main.head,), leaning),
        )
        for index, pitch in enumerate(pitches)
    ]


def _perform(
    heads: Sequence[PlacedHead], bpm: float, marks: Sequence[tuple[Fraction, Mark]] = ()
) -> list[Note]:
    tempo = (Fraction(0), Mark(0.0, MarkKind.TEMPO, quarter_bpm=bpm))
    return list(perform("Test", [Measure(Fraction(4), list(heads), [tempo, *marks])], ()).notes)


@pytest.mark.parametrize("bpm", [60.0, 90.0, 120.0])
def test_grace_note_is_equally_quick_at_every_tempo(bpm: float) -> None:
    main = _main(2, 64)
    notes = _perform([_main(0, 60, 2.0), main, *_graces(main, [62])], bpm)
    grace = next(note for note in notes if note.midi_pitch == 62)
    assert (2.0 - grace.start_beat) * 60 / bpm == pytest.approx(0.08, abs=0.001)
    assert next(note for note in notes if note.midi_pitch == 64).start_beat == 2.0


def test_grace_notes_leave_half_of_a_short_note_before_them() -> None:
    main = _main(0.25, 64, 0.25)
    notes = _perform([_main(0, 60, 0.25), main, *_graces(main, [62])], 120.0)
    assert [note.start_beat for note in notes] == [0.0, 0.125, 0.25]


def test_many_grace_notes_are_not_squeezed_together() -> None:
    main = _main(1, 72)
    pitches = list(range(60, 72))
    notes = _perform([_main(0, 48), main, *_graces(main, pitches)], 60.0)
    starts = [note.start_beat for note in notes if note.midi_pitch in pitches]
    assert starts[1] - starts[0] == pytest.approx(0.05, abs=0.001)


def test_grace_note_at_the_very_start_moves_its_main_note() -> None:
    main = _main(0, 64)
    notes = _perform([main, _main(0, 48, staff=1), *_graces(main, [62])], 60.0)
    assert [(note.midi_pitch, round(note.start_beat, 2)) for note in notes] == [
        (48, 0.0),
        (62, 0.0),
        (64, 0.08),
    ]


def test_strong_accent_does_not_reach_the_grace_note() -> None:
    main = _main(2, 64)
    accent = (Fraction(2), Mark(0.0, MarkKind.STRONG_ACCENT, loudness=112))
    notes = _perform([main, *_graces(main, [62])], 60.0, [accent])
    assert [(note.midi_pitch, note.loudness) for note in notes] == [(62, 80), (64, 112)]


@pytest.mark.parametrize(
    ("grace", "main", "expected"),
    [
        (Fraction(1, 2), Fraction(1), Fraction(1, 2)),
        (Fraction(1, 2), Fraction(3), Fraction(2)),
        (Fraction(1, 4), Fraction(1), Fraction(0)),
    ],
)
def test_leaning_grace_note_shares_its_main_note(
    grace: Fraction, main: Fraction, expected: Fraction
) -> None:
    assert leaning_length(grace, main) == expected


def test_leaning_grace_note_plays_on_the_beat() -> None:
    main = _main(1, 64)
    notes = _perform([main, *_graces(main, [65], Fraction(1, 2))], 60.0)
    assert [(note.midi_pitch, note.start_beat, note.duration_beats) for note in notes] == [
        (65, 1.0, 0.5),
        (64, 1.5, 0.5),
    ]
