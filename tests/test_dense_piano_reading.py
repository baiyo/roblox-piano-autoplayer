#stellovate

from __future__ import annotations

from fractions import Fraction

import pytest

from roblox_piano.recognition.barline_finder import BarlineFinder
from roblox_piano.recognition.dot_counter import DotCounter
from roblox_piano.recognition.geometry import Box
from roblox_piano.recognition.measure_reader import MeasureReader
from roblox_piano.recognition.notation import (
    Barline,
    Event,
    Mark,
    MarkKind,
    Measure,
    NoteHead,
    PlacedHead,
    StemDirection,
    SystemNotation,
    Tuplet,
    Volta,
)
from roblox_piano.recognition.note_event_finder import NoteEventFinder
from roblox_piano.recognition.page_shapes import PageShapes, Shape
from roblox_piano.recognition.performance import perform
from roblox_piano.recognition.rest_finder import RestFinder
from roblox_piano.recognition.rhythm import MeasureTimer
from roblox_piano.recognition.shared_dots import drop_borrowed_dots
from roblox_piano.recognition.staves import Staff, System
from roblox_piano.recognition.stem_finder import StemFinder
from roblox_piano.recognition.system_shapes import SystemLimits, SystemShapes
from roblox_piano.recognition.text_marks import TextLine, interpret_text

UP, DOWN = StemDirection.UP, StemDirection.DOWN
QUARTER, EIGHTH, SIXTEENTH = Fraction(1), Fraction(1, 2), Fraction(1, 4)
SPACE = 5.0


def make_event(
    x: float,
    duration: Fraction,
    staff: int = 0,
    beam: int | None = None,
    stem: StemDirection = UP,
    position: int = 0,
) -> Event:
    head = NoteHead(Box(x, 0.0, x + 1.0, 1.0), staff, position, duration, False)
    beams = frozenset() if beam is None else frozenset({beam})
    return Event(x, staff, duration, (head,), stem, beams)


def make_run(
    x: float,
    duration: Fraction,
    count: int,
    beam: int,
    staff: int = 0,
    stem: StemDirection = UP,
) -> list[Event]:
    return [make_event(x + 2 * index, duration, staff, beam, stem) for index in range(count)]


def solve(
    events: list[Event],
    meter: Fraction,
    tuplets: list[Tuplet] | None = None,
) -> tuple[list[Fraction], tuple[str, ...]]:
    timing = MeasureTimer(events, tuplets or [], meter, 1.0, may_be_short=False).solve()
    return [timing.starts[id(event)] for event in events], timing.warnings


def make_box_shape(x0: float, y0: float, x1: float, y1: float) -> Shape:
    corners = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    return Shape((corners,), Box(x0, y0, x1, y1), False)


def make_page(*shapes: Shape) -> SystemShapes:
    system = System((Staff(50.0, 500.0, 100.0, SPACE), Staff(50.0, 500.0, 160.0, SPACE)))
    limits = SystemLimits(60.0, 220.0, 20.0, 260.0)
    return SystemShapes(PageShapes(shapes, (), 600.0, 800.0), system, limits)


def make_head(x: float, y: float, duration: Fraction) -> NoteHead:
    position = round((120.0 - y) / 2.5)
    return NoteHead(Box(x, y - 2.5, x + 6.0, y + 2.5), 0, position, duration, False)


def test_run_after_a_melody_note_starts_after_its_hidden_rest() -> None:
    melody = [make_event(0.0, Fraction(3, 2), position=14), make_event(10.0, Fraction(3, 2))]
    runs = [
        *make_run(1.0, SIXTEENTH, 5, 0, stem=DOWN),
        *make_run(11.0, SIXTEENTH, 5, 1, stem=DOWN),
    ]
    bass = [make_event(0.0, Fraction(3, 2), 1), make_event(10.0, Fraction(3, 2), 1)]
    starts, warnings = solve([*melody, *runs, *bass], Fraction(3))
    assert warnings == ()
    assert starts[2:12] == [
        *(SIXTEENTH * step for step in range(1, 6)),
        *(SIXTEENTH * step for step in range(7, 12)),
    ]


def test_triplets_crossing_to_the_other_staff_follow_each_other() -> None:
    held = make_event(0.0, Fraction(4), 1, stem=StemDirection.NONE)
    upper = [
        *make_run(0.2, EIGHTH, 3, 0),
        *make_run(6.2, EIGHTH, 3, 1),
        *make_run(12.2, EIGHTH, 3, 2),
    ]
    lower = make_run(18.2, EIGHTH, 3, 3, staff=1)
    tuplet = Tuplet(0, 0.0, 5.0, 3, 0, frozenset(upper[:3]))
    starts, warnings = solve([held, *upper, *lower], Fraction(4), [tuplet])
    assert warnings == ()
    assert starts == [Fraction(0), *(Fraction(step, 3) for step in range(12))]


def test_one_stem_through_both_staves_is_one_moment() -> None:
    top = make_event(0.0, SIXTEENTH, 0, 0)
    line = make_run(0.0, SIXTEENTH, 8, 0, staff=1)
    bass = [make_event(4.0 * index, EIGHTH, 1, 1, DOWN) for index in range(4)]
    starts, warnings = solve([top, *line, *bass], Fraction(2))
    assert warnings == ()
    assert starts[:9] == [Fraction(0), *(SIXTEENTH * step for step in range(8))]


def test_dot_of_the_upper_voice_does_not_lengthen_the_run_on_the_same_head() -> None:
    upper = [make_event(2.0, Fraction(3, 8)), make_event(0.0, EIGHTH)]
    run = make_run(0.0, Fraction(1, 8), 4, 0, stem=DOWN)
    run[1] = Event(2.0, 0, Fraction(3, 16), upper[0].heads, DOWN, frozenset({0}))
    run[0] = Event(0.0, 0, Fraction(1, 8), upper[1].heads, DOWN, frozenset({0}))
    events = drop_borrowed_dots([*upper, *run])
    assert [event.duration for event in events] == [
        Fraction(3, 8),
        EIGHTH,
        *(Fraction(1, 8) for _ in range(4)),
    ]


def test_dotted_run_in_two_voices_keeps_its_dot() -> None:
    dotted = make_event(0.0, Fraction(3, 4), beam=0, stem=DOWN)
    run = [dotted, make_event(4.0, SIXTEENTH, beam=0, stem=DOWN)]
    upper = Event(0.0, 0, Fraction(3, 2), dotted.heads, UP)
    assert drop_borrowed_dots([upper, *run]) == [upper, *run]


def test_tight_notes_stay_on_their_own_stems() -> None:
    first, second = make_head(100.0, 110.0, QUARTER), make_head(106.2, 107.5, QUARTER)
    lines = [make_box_shape(x, 109.0, x + 0.4, 135.0) for x in (99.9, 106.1)]
    stems = StemFinder(make_page(*lines)).find_stems([first, second], [])
    assert [stem.heads for stem in stems] == [(first,), (second,)]


def test_half_chord_on_the_stem_of_a_run_is_held() -> None:
    chord = [make_head(100.0, y, Fraction(2)) for y in (100.0, 110.0)]
    following = make_head(120.0, 110.0, QUARTER)
    lines = [make_box_shape(x, y, x + 0.4, 135.0) for x, y in ((99.9, 98.0), (119.9, 109.0))]
    beam = make_box_shape(99.9, 133.0, 120.3, 135.5)
    page = make_page(*lines, beam)
    finder = StemFinder(page)
    stems = finder.find_stems([*chord, following], [])
    beams = finder.find_beams(stems)
    dots = DotCounter(page, stems)
    events = NoteEventFinder(page, dots).find([*chord, following], stems, beams, [])
    assert [(event.duration, event.heads) for event in events] == [
        (Fraction(2), tuple(chord)),
        (EIGHTH, (chord[1],)),
        (EIGHTH, (following,)),
    ]


def test_stacked_tremolo_bars_are_not_rests() -> None:
    bars = [make_box_shape(200.0, y, 208.0, y + 2.5) for y in (105.0, 109.0, 113.0)]
    page = make_page(*bars)
    assert RestFinder(page, DotCounter(page, [])).find() == []
    alone = make_page(bars[0])
    assert len(RestFinder(alone, DotCounter(alone, [])).find()) == 1


@pytest.mark.parametrize("text", ["Tempo I", "?empo l", "Tempo primo"])
def test_first_tempo_returns_to_the_opening_speed(text: str) -> None:
    returning = interpret_text(TextLine(text, Box(0.0, 0.0, 1.0, 1.0)))
    assert returning is not None
    marks = [
        Mark(0.0, MarkKind.TEMPO, 180.0),
        Mark(0.0, MarkKind.TEMPO, 70.0),
        returning,
    ]
    measures = [
        Measure(
            Fraction(4),
            [PlacedHead(Fraction(0), Fraction(4), 60, make_head(0.0, 110.0, Fraction(4)))],
            [(Fraction(0), mark)],
        )
        for mark in marks
    ]
    changes = perform("Presto", measures, []).tempo_changes
    assert [change.quarter_bpm for change in changes] == [180.0, 70.0, 180.0]


def test_ending_bracket_in_the_first_bar_of_a_line_is_found() -> None:
    bracket = [make_box_shape(90.0, 80.0, 300.0, 80.4), make_box_shape(90.0, 80.0, 90.4, 90.0)]
    digits = [(Box(94.0, 82.0, 97.0, 88.0), 1)]
    voltas = BarlineFinder(make_page(*bracket)).find_voltas(digits, [Barline(300.0)])
    assert [volta.passes for volta in voltas] == [frozenset({1})]


def test_ending_bracket_continues_on_the_next_line() -> None:
    reader = MeasureReader()
    for volta in (Volta(50.0, 100.0, frozenset({1})), Volta(0.0, 100.0, frozenset())):
        notation = SystemNotation(2, 1.0, 0.0, 100.0, barlines=[Barline(50.0), Barline(100.0)])
        notation.events = [make_event(x, Fraction(4), stem=StemDirection.NONE) for x in (20.0, 70.0)]
        notation.voltas = [volta]
        reader.read_system(notation)
    assert [sorted(measure.passes) for measure in reader.measures] == [[], [1], [1], [1]]
