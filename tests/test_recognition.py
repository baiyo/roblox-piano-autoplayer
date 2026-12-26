#stellovate

from __future__ import annotations

from fractions import Fraction
from pathlib import Path

import pymupdf
import pytest

from roblox_piano.recognition.errors import UnreadablePdfError, UnsupportedSheetError
from roblox_piano.recognition.geometry import Box
from roblox_piano.recognition.notation import (
    Accidental,
    Clef,
    Event,
    Mark,
    MarkKind,
    Measure,
    NoteHead,
    PlacedHead,
    StemDirection,
)
from roblox_piano.recognition.performance import perform
from roblox_piano.recognition.pitch import StaffPitchReader
from roblox_piano.recognition.rhythm import MeasureTimer
from roblox_piano.recognition.vector_pdf import read_vector_pdf

EIGHTH = Fraction(1, 2)
QUARTER = Fraction(1)
WHOLE = Fraction(4)
TREBLE_CLEF = Clef(0.0, 0, 32, 2)
BASS_CLEF = Clef(0.0, 0, 24, 6)


def make_head(position: int, duration: Fraction = QUARTER, x: float = 0.0) -> NoteHead:
    return NoteHead(Box(x, 0.0, x + 1.0, 1.0), 0, position, duration, False)


def make_event(x: float, duration: Fraction, stem: StemDirection = StemDirection.UP) -> Event:
    return Event(x, 0, duration, (make_head(0, duration, x),), stem)


def make_measure(head: NoteHead, marks: list[tuple[Fraction, Mark]] | None = None) -> Measure:
    return Measure(WHOLE, [PlacedHead(Fraction(0), WHOLE, 60, head)], marks or [])


@pytest.mark.parametrize(
    ("clef", "position", "expected_pitch"),
    [
        (TREBLE_CLEF, 2, 67),
        (TREBLE_CLEF, -2, 60),
        (TREBLE_CLEF, 8, 77),
        (BASS_CLEF, 6, 53),
        (BASS_CLEF, 10, 60),
    ],
)
def test_clef_sets_the_pitch(clef: Clef, position: int, expected_pitch: int) -> None:
    reader = StaffPitchReader(0)
    reader.set_clef(clef)

    assert reader.pitch_of(make_head(position)) == expected_pitch


def test_accidental_overrides_key_until_the_next_measure() -> None:
    reader = StaffPitchReader(0)
    reader.set_key({6: -1})
    natural = make_head(4)
    natural.accidental = 0

    assert reader.pitch_of(make_head(4)) == 70
    assert reader.pitch_of(natural) == 71
    assert reader.pitch_of(make_head(4)) == 71
    reader.begin_measure()
    assert reader.pitch_of(make_head(4)) == 70


def test_three_flats_are_read_as_a_key_signature() -> None:
    reader = StaffPitchReader(0)
    flats = [
        Accidental(Box(index * 1.0, 0.0, index + 0.9, 2.0), 0, position, -1)
        for index, position in enumerate((4, 7, 3))
    ]

    result = reader.read_key(flats, [], 1.0)

    assert result == ({6: -1, 2: -1, 5: -1}, flats)


def test_sequential_notes_start_one_after_another() -> None:
    events = [make_event(index * 5.0, QUARTER) for index in range(4)]

    timing = MeasureTimer(events, [], WHOLE, 1.0, False).solve()

    assert [timing.starts[id(event)] for event in events] == [0, 1, 2, 3]
    assert timing.length == WHOLE
    assert not timing.warnings


def test_overfull_measure_is_reported() -> None:
    events = [make_event(index * 5.0, QUARTER) for index in range(5)]

    timing = MeasureTimer(events, [], WHOLE, 1.0, False).solve()

    assert timing.warnings


def test_tied_notes_become_one_long_note() -> None:
    first = make_head(0, WHOLE)
    first.starts_tie = True
    second = make_head(0, WHOLE)
    second.ends_tie = True

    score = perform("Tie", [make_measure(first), make_measure(second)], [])

    assert [(note.start_beat, note.duration_beats) for note in score.notes] == [(0.0, 8.0)]


def test_tie_that_jumps_over_a_short_note_is_still_joined() -> None:
    first = make_head(0, QUARTER)
    first.starts_tie = True
    second = make_head(0, WHOLE)
    second.ends_tie = True
    opening = Measure(
        QUARTER + EIGHTH,
        [
            PlacedHead(Fraction(0), QUARTER, 43, first),
            PlacedHead(QUARTER, EIGHTH, 55, make_head(7, EIGHTH)),
        ],
        [],
    )

    score = perform("Tie", [opening, make_measure(second)], [])

    assert (0.0, 5.5) in [(note.start_beat, note.duration_beats) for note in score.notes]


def test_repeated_section_plays_twice() -> None:
    measure = make_measure(make_head(0, WHOLE))
    measure.ends_repeat = True

    score = perform("Repeat", [measure], [])

    assert score.measure_starts == (0.0, 4.0)


def test_rit_slows_down_until_a_tempo() -> None:
    measures = [
        make_measure(
            make_head(0, WHOLE),
            [
                (Fraction(0), Mark(0.0, MarkKind.TEMPO, 100.0)),
                (Fraction(2), Mark(1.0, MarkKind.SLOW_DOWN)),
            ],
        ),
        make_measure(make_head(0, WHOLE), [(Fraction(0), Mark(0.0, MarkKind.RESTORE))]),
    ]

    changes = perform("Rit", measures, []).tempo_changes
    slowing = [change.quarter_bpm for change in changes if 2 <= change.start_beat < 4]

    assert slowing == sorted(slowing, reverse=True)
    assert slowing[-1] == pytest.approx(70.0)
    assert (changes[-1].start_beat, changes[-1].quarter_bpm) == (4.0, 100.0)


def test_missing_tempo_is_reported() -> None:
    score = perform("Plain", [make_measure(make_head(0, WHOLE))], [])

    assert score.tempo_changes[0].quarter_bpm == 120.0
    assert any("tempo" in warning for warning in score.warnings)


@pytest.mark.parametrize(
    ("has_picture", "error"),
    [(False, UnreadablePdfError), (True, UnsupportedSheetError)],
)
def test_pdf_without_drawn_music_is_rejected(
    tmp_path: Path,
    has_picture: bool,
    error: type[Exception],
) -> None:
    path = tmp_path / "sheet.pdf"
    with pymupdf.open() as document:
        page = document.new_page()
        if has_picture:
            pixels = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, 20, 20), False)
            pixels.clear_with(200)
            page.insert_image(page.rect, pixmap=pixels)
        document.save(path)

    with pytest.raises(error):
        read_vector_pdf(path)


def test_file_that_is_not_a_pdf_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "sheet.pdf"
    path.write_bytes(b"not a pdf")

    with pytest.raises(UnreadablePdfError):
        read_vector_pdf(path)
