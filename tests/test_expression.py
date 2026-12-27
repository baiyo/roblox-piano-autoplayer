#stellovate

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction

import pytest

from roblox_piano.recognition.geometry import Box
from roblox_piano.recognition.notation import (
    Mark,
    MarkKind,
    Measure,
    NoteHead,
    Ornament,
    PlacedHead,
)
from roblox_piano.recognition.performance import perform
from roblox_piano.recognition.text_marks import TextLine, interpret_text
from roblox_piano.score.model import DEFAULT_LOUDNESS, PedalSpan, Score, TempoChange

MEASURE_LENGTH = Fraction(4)
TimedMark = tuple[float, Mark]


def _head(staff: int = 0) -> NoteHead:
    return NoteHead(Box(0.0, 0.0, 1.0, 1.0), staff, 0, Fraction(1), False)


def _placed(
    offset: float,
    pitch: int = 60,
    duration: float = 1.0,
    head: NoteHead | None = None,
) -> PlacedHead:
    return PlacedHead(Fraction(offset), Fraction(duration), pitch, head or _head())


def _quarters(staff: int = 0) -> list[PlacedHead]:
    return [_placed(beat, 60 + beat, head=_head(staff)) for beat in range(4)]


def _mark(kind: MarkKind, loudness: int | None = None, staff: int | None = None) -> Mark:
    return Mark(0.0, kind, staff=staff, loudness=loudness)


def _perform(*measures: tuple[Sequence[PlacedHead], Sequence[TimedMark]]) -> Score:
    tempo = (Fraction(0), Mark(0.0, MarkKind.TEMPO, quarter_bpm=60.0))
    written = [
        Measure(
            MEASURE_LENGTH,
            list(heads),
            [(Fraction(offset), mark) for offset, mark in marks],
        )
        for heads, marks in measures
    ]
    written[0].marks.insert(0, tempo)
    return perform("Test", written, ())


def _loudness(score: Score) -> list[int]:
    return [note.loudness for note in score.notes]


def test_notes_without_dynamics_keep_the_default() -> None:
    assert _loudness(_perform((_quarters(), []))) == [DEFAULT_LOUDNESS] * 4


def test_dynamic_lasts_until_the_next_one() -> None:
    marks = [(0.0, _mark(MarkKind.DYNAMIC, 49)), (2.0, _mark(MarkKind.DYNAMIC, 96))]
    assert _loudness(_perform((_quarters(), marks))) == [49, 49, 96, 96]


def test_dynamic_on_one_staff_leaves_the_other_alone() -> None:
    marks = [(0.0, _mark(MarkKind.DYNAMIC, 33, staff=1))]
    upper = [_placed(0, 72)]
    lower = [_placed(0, 48, head=_head(1))]
    score = _perform(([*upper, *lower], marks))
    assert {note.staff: note.loudness for note in score.notes} == {0: DEFAULT_LOUDNESS, 1: 33}


def test_hairpin_ramps_to_the_next_dynamic() -> None:
    marks = [
        (0.0, _mark(MarkKind.DYNAMIC, 48)),
        (0.0, _mark(MarkKind.LOUDER)),
        (4.0, _mark(MarkKind.LOUDNESS_CHANGE_END)),
    ]
    score = _perform((_quarters(), marks), (_quarters(), [(0.0, _mark(MarkKind.DYNAMIC, 112))]))
    assert _loudness(score) == [48, 64, 80, 96, 112, 112, 112, 112]


def test_hairpin_without_a_target_moves_one_level() -> None:
    marks = [
        (0.0, _mark(MarkKind.SOFTER)),
        (2.0, _mark(MarkKind.LOUDNESS_CHANGE_END)),
    ]
    assert _loudness(_perform((_quarters(), marks))) == [80, 72, 64, 64]


def test_crescendo_text_ramps_to_the_next_dynamic() -> None:
    marks = [(0.0, _mark(MarkKind.DYNAMIC, 32)), (0.0, _mark(MarkKind.LOUDER_TEXT))]
    score = _perform((_quarters(), marks), (_quarters(), [(0.0, _mark(MarkKind.DYNAMIC, 96))]))
    assert _loudness(score)[:5] == [32, 48, 64, 80, 96]


def test_accent_is_louder_but_capped() -> None:
    soft, loud = _head(), _head()
    soft.is_accented = loud.is_accented = True
    heads = [_placed(0, head=soft), _placed(1), _placed(2, head=loud)]
    marks = [(2.0, _mark(MarkKind.DYNAMIC, 126))]
    assert _loudness(_perform((heads, marks))) == [96, 80, 126]


def test_staccato_halves_the_note() -> None:
    head = _head()
    head.is_staccato = True
    assert _perform(([_placed(0, head=head)], [])).notes[0].duration_beats == 0.5


def test_arpeggio_rolls_upward_and_ends_together() -> None:
    heads = [_head(), _head(), _head()]
    for head in heads:
        head.arpeggio = 1
    placed = [_placed(0, pitch, 2.0, head) for pitch, head in zip((67, 60, 64), heads)]
    notes = _perform((placed, [])).notes
    assert [note.midi_pitch for note in notes] == [60, 64, 67]
    assert [note.start_beat for note in notes] == pytest.approx([0.0, 0.04, 0.08], abs=0.005)
    assert [note.start_beat + note.duration_beats for note in notes] == pytest.approx([2.0] * 3)


def test_fermata_on_both_staves_is_one_hold() -> None:
    marks = [
        (2.0, _mark(MarkKind.HOLD, staff=0)),
        (2.0, _mark(MarkKind.HOLD, staff=1)),
    ]
    score = _perform((_quarters(), marks))
    assert score.tempo_changes == (
        TempoChange(0.0, 60.0),
        TempoChange(2.0, 60.0 / 1.75),
        TempoChange(3.0, 60.0),
    )


def test_trill_alternates_with_the_upper_neighbour() -> None:
    head = _head()
    head.ornament = Ornament.TRILL
    head.semitones_above = 1
    notes = _perform(([_placed(0, 64, 1.0, head)], [])).notes
    assert len(notes) > 4
    assert [note.midi_pitch for note in notes[:4]] == [64, 65, 64, 65]
    assert notes[-1].start_beat + notes[-1].duration_beats == pytest.approx(1.0)


def test_swing_delays_off_beats_until_straight() -> None:
    eighths = [_placed(index / 2, 60 + index, 0.5) for index in range(8)]
    score = _perform(
        (eighths, [(0.0, _mark(MarkKind.SWING))]),
        (eighths, [(0.0, _mark(MarkKind.STRAIGHT))]),
    )
    starts = [note.start_beat for note in score.notes]
    assert starts[:4] == pytest.approx([0.0, 2 / 3, 1.0, 5 / 3])
    assert starts[8:12] == [4.0, 4.5, 5.0, 5.5]


def test_swing_leaves_sixteenths_alone() -> None:
    sixteenths = [_placed(index / 4, 60 + index, 0.25) for index in range(4)]
    score = _perform((sixteenths, [(0.0, _mark(MarkKind.SWING))]))
    assert [note.start_beat for note in score.notes] == [0.0, 0.25, 0.5, 0.75]


def test_pedal_marks_become_spans() -> None:
    marks = [
        (0.0, _mark(MarkKind.PEDAL_DOWN)),
        (2.0, _mark(MarkKind.PEDAL_UP)),
        (2.0, _mark(MarkKind.PEDAL_DOWN)),
        (4.0, _mark(MarkKind.PEDAL_UP)),
    ]
    assert _perform((_quarters(), marks)).pedal_spans == (PedalSpan(0.0, 2.0), PedalSpan(2.0, 4.0))


def test_slur_flag_reaches_the_note() -> None:
    head = _head()
    head.is_slurred = True
    notes = _perform(([_placed(0, head=head), _placed(1, 62)], [])).notes
    assert [note.is_slurred for note in notes] == [True, False]


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("cresc.", MarkKind.LOUDER_TEXT),
        ("dim.", MarkKind.SOFTER_TEXT),
        ("decresc.", MarkKind.SOFTER_TEXT),
        ("Swing", MarkKind.SWING),
        ("straight", MarkKind.STRAIGHT),
        ("Tempo", MarkKind.RESTORE),
        ("?empo", MarkKind.RESTORE),
        ("a tempo", MarkKind.RESTORE),
        ("Tempo I", MarkKind.FIRST_TEMPO),
    ],
)
def test_words_are_understood(text: str, kind: MarkKind) -> None:
    mark = interpret_text(TextLine(text, Box(0.0, 0.0, 1.0, 1.0)))
    assert mark is not None
    assert mark.kind is kind


def test_rubato_does_not_change_anything() -> None:
    assert interpret_text(TextLine("rubato", Box(0.0, 0.0, 1.0, 1.0))) is None


@pytest.mark.parametrize(("is_estimated", "bpm"), [(True, 90.0), (False, 132.0)])
def test_an_estimated_tempo_is_slowed_for_very_fast_runs(is_estimated: bool, bpm: float) -> None:
    head = _quarters()[0].head
    run = [PlacedHead(Fraction(step, 8), Fraction(1, 8), 60, head) for step in range(32)]
    tempo = Mark(0.0, MarkKind.TEMPO, quarter_bpm=132.0, is_estimated=is_estimated)
    assert perform("Test", [Measure(Fraction(4), run, [(Fraction(0), tempo)])], ()).tempo_changes[
        0
    ] == TempoChange(0.0, bpm)
