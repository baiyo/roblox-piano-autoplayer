#stellovate

from __future__ import annotations

from pathlib import Path
from typing import Any

import pymupdf
import pytest

from roblox_piano.recognition.vector_pdf import read_vector_pdf
from roblox_piano.score.model import Score

SHEETS = Path(__file__).parent / "sheets" / "symbols.pdf"
PAGES = [
    line.removeprefix("% ")
    for line in SHEETS.with_suffix(".ly").read_text().split("\n\n", 1)[1].splitlines()
    if line.startswith("% ")
]
QUARTERS_AFTER = "2:76/2 4:84/1 5:83/1 6:81/1 7:79/1"

# Each note is written as beat:key/length@loudness, without the loudness where it is the usual one.
RIGHT_HAND = {
    "arpeggios": (
        "0:60/2 0.0667:64/1.93 0.133:67/1.87 0.2:72/1.8 2:72/2 2.07:67/1.93 2.13:64/1.87 "
        "2.2:60/1.8 4:60/2 4.07:64/1.93 4.13:67/1.87 4.2:72/1.8 6:60/2 6:64/2 6:67/2 6:72/2"
    ),
    "articulations_above": (
        "0:72/0.5 1:74/0.25 2:76/1 3:77/1@96 4:72/1@104 5:74/0.75 6:76/0.5@96 7:77/0.5@104"
    ),
    "articulations_below": (
        "0:60/0.5 1:62/0.25 2:64/1 3:65/1@96 4:60/1@104 5:62/0.75 6:64/0.5@96 7:65/0.5@104"
    ),
    "breath_mark": "0:72/1 1:74/0.75 2:76/1 3:77/1 4:84/1 5:83/1 6:81/1 7:79/1",
    "breve_and_longa": "0:72/8 8:72/16",
    "dal_segno_al_coda": (
        "0:72/2 2:74/2 4:76/2 6:77/2 8:79/2 10:81/2 12:83/2 14:84/2 "
        "16:76/2 18:77/2 20:79/2 22:81/2 24:74/2 26:76/2"
    ),
    "delayed_turn": (
        "0:72/1 1:79/1.47 2.47:81/0.133 2.6:79/0.133 2.73:77/0.133 2.87:79/0.133 "
        "3:76/1 4:84/1 5:83/1 6:81/1 7:79/1"
    ),
    "fermata_on_barline": "0:72/1 1:74/1 2:76/1 3:77/0.875 4:72/4",
    "ghost_notes": "0:72/1 2:76/1 6:74/2",
    "glissando": (
        "0:72/1.4 1.4:74/0.1 1.5:76/0.1 1.6:77/0.1 1.7:79/0.1 1.8:81/0.1 1.9:83/0.1 "
        "2:84/2 4:84/1 5:83/1 6:81/1 7:79/1"
    ),
    "long_rests": "0:72/1 1:74/1 2:76/1 3:77/1 24:79/4 88:81/4",
    "mordent": f"0:72/1 1:74/0.133 1.13:72/0.133 1.27:74/0.733 {QUARTERS_AFTER}",
    "niente_hairpins": (
        "0:72/1@16 1:74/1@43 2:76/1@69 3:77/1@96 4:72/1@96 5:74/1@76 6:76/1@56 7:77/1@36"
    ),
    "octave_clefs": (
        "0:60/1 1:62/1 2:84/1 3:86/1 4:48/1 5:50/1 6:96/1 7:98/1 8:48/1 9:50/1 10:60/1 11:62/1"
    ),
    "octave_lines": (
        "0:84/1 1:86/1 2:88/1 3:89/1 4:96/1 5:98/1 6:100/1 7:101/1 8:72/4 "
        "12:60/1 13:62/1 14:64/1 15:65/1 17:50/1 18:52/1 19:53/1 20:72/4"
    ),
    "percussion_clef": "",
    "quarter_tones": "0:72/1 1:72/1 2:71/1 3:73/1 4:72/4",
    "slashed_turn": (
        f"0:72/1 1:72/0.133 1.13:74/0.133 1.27:76/0.133 1.4:74/0.6 {QUARTERS_AFTER}"
    ),
    "tied_grace_notes": "0:72/1 1:76/1 1.5:79/0.5 1.87:76/2.13 4:74/4",
    "turn": f"0:72/1 1:76/0.133 1.13:74/0.133 1.27:72/0.133 1.4:74/0.6 {QUARTERS_AFTER}",
    "two_bar_simile": (
        "0:72/1 1:74/1 2:76/1 3:77/1 4:79/1 5:77/1 6:76/1 7:74/1 "
        "8:72/1 9:74/1 10:76/1 11:77/1 12:79/1 13:77/1 14:76/1 15:74/1 16:72/4"
    ),
    "una_corda": "0:72/4@64 4:76/4@64 8:74/4 8:77/4",
    "upper_mordent": f"0:72/1 1:74/0.133 1.13:76/0.133 1.27:74/0.733 {QUARTERS_AFTER}",
}


def _read(name: str, folder: Path) -> Score:
    open_document: Any = pymupdf.open
    path = folder / f"{name}.pdf"
    with open_document(SHEETS) as sheets, open_document() as single:
        single.insert_pdf(sheets, from_page=PAGES.index(name), to_page=PAGES.index(name))
        single.save(path)
    return read_vector_pdf(path)


def _right_hand(score: Score) -> str:
    return " ".join(
        f"{note.start_beat:.3g}:{note.midi_pitch}/{note.duration_beats:.3g}"
        + (f"@{note.loudness}" if note.loudness != 80 else "")
        for note in score.notes
        if note.staff == 0
    )


@pytest.mark.parametrize("name", RIGHT_HAND)
def test_symbol_is_played_as_written(name: str, tmp_path: Path) -> None:
    assert _right_hand(_read(name, tmp_path)) == RIGHT_HAND[name]


@pytest.mark.parametrize(
    ("name", "warning"),
    [
        ("quarter_tones", "a quarter tone was played as the nearest piano key"),
        ("percussion_clef", "a staff without pitches is not played"),
    ],
)
def test_symbols_that_a_piano_cannot_play_are_reported(
    name: str,
    warning: str,
    tmp_path: Path,
) -> None:
    assert _read(name, tmp_path).warnings == (f"Near measure 1: {warning}.",)


def test_pedal_brackets_are_held_until_their_ends(tmp_path: Path) -> None:
    spans = _read("pedal_brackets", tmp_path).pedal_spans
    assert [(span.start_beat, span.end_beat) for span in spans] == [(0.0, 2.0), (2.0, 4.0)]


@pytest.mark.parametrize(
    ("name", "start", "end", "keys", "count"),
    [
        ("trill_with_sharp", 1, 2, (77, 80), 8),
        ("two_note_tremolo", 0, 2, (72, 76), 8),
        ("two_note_tremolo", 4, 8, (72, 76), 16),
        ("tremolo", 0, 2, (72, 72), 8),
        ("tremolo", 2, 3, (74, 74), 8),
        ("grace_runs", 4, 7.7, (74, 76), 29),
    ],
)
def test_repeated_notes_alternate_evenly(
    name: str,
    start: float,
    end: float,
    keys: tuple[int, int],
    count: int,
    tmp_path: Path,
) -> None:
    notes = [
        note
        for note in _read(name, tmp_path).notes
        if note.staff == 0 and start <= note.start_beat < end
    ]
    assert [note.midi_pitch for note in notes] == [keys[index % 2] for index in range(count)]
    lengths = {round(after.start_beat - note.start_beat, 3) for note, after in zip(notes, notes[1:])}
    assert len(lengths) == 1


def test_unusual_tuplets_fill_their_beats(tmp_path: Path) -> None:
    starts = [note.start_beat for note in _read("tuplets", tmp_path).notes if note.staff == 0]
    per_beat = [sum(1 for start in starts if beat <= start < beat + 1) for beat in range(4)]
    assert per_beat == [10, 11, 13, 1]


def test_graces_after_a_trill_stay_inside_its_bar(tmp_path: Path) -> None:
    notes = [note for note in _read("grace_runs", tmp_path).notes if note.staff == 0]
    after_trill = [note.midi_pitch for note in notes if 7.7 < note.start_beat < 8]
    assert after_trill == [72, 74]
