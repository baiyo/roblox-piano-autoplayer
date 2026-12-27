#stellovate

from __future__ import annotations

from dataclasses import replace
from fractions import Fraction

import pytest

from roblox_piano.recognition.beam_blocks import _place_blocks
from roblox_piano.recognition.dot_counter import DotCounter
from roblox_piano.recognition.geometry import Box, bounding_box
from roblox_piano.recognition.glyph_classifier import GlyphMatch, classify_music_glyph
from roblox_piano.recognition.notation import (
    Barline,
    Event,
    NoteHead,
    StemDirection,
    SystemNotation,
    Tuplet,
)
from roblox_piano.recognition.note_event_finder import NoteEventFinder
from roblox_piano.recognition.octave_shift_finder import OctaveShiftFinder
from roblox_piano.recognition.page_shapes import PageShapes, Segment, Shape
from roblox_piano.recognition.rhythm import MeasureTimer
from roblox_piano.recognition.signature_finder import SignatureFinder
from roblox_piano.recognition.staves import Staff, System
from roblox_piano.recognition.system_shapes import Glyph, SystemLimits, SystemShapes
from roblox_piano.recognition.tie_finder import TieFinder
from roblox_piano.recognition.written_lengths import WrittenLengths

EIGHTH = Fraction(1, 2)
SIXTEENTH = Fraction(1, 4)
SPACE = 5.0
TREBLE = Staff(50.0, 500.0, 100.0, SPACE)
BASS = Staff(50.0, 500.0, 160.0, SPACE)
CLEF_BOX = Box(54.0, 93.0, 66.0, 126.0)


def make_event(
    x: float,
    duration: Fraction,
    staff: int = 0,
    beams: frozenset[int] = frozenset(),
    stem: StemDirection = StemDirection.UP,
    position: int = 0,
) -> Event:
    head = NoteHead(Box(x, 0.0, x + 1.0, 1.0), staff, position, duration, False)
    return Event(x, staff, duration, (head,), stem, beams)


def make_shape(box: Box, character: str | None = None) -> Shape:
    corners = ((box.x0, box.y0), (box.x1, box.y0), (box.x1, box.y1), (box.x0, box.y1))
    return Shape((corners,), box, False, character)


def make_page(shapes: list[Shape], segments: list[Segment] | None = None) -> SystemShapes:
    page = PageShapes(tuple(shapes), tuple(segments or []), 600.0, 800.0)
    return SystemShapes(page, System((TREBLE, BASS)), SystemLimits(60.0, 220.0, 20.0, 260.0))


def test_digit_over_part_of_a_beam_shortens_only_its_own_notes() -> None:
    beam = frozenset({0})
    events = [
        make_event(0.0, SIXTEENTH, beams=beam),
        make_event(10.0, SIXTEENTH, beams=beam),
        make_event(20.0, EIGHTH, beams=beam),
        make_event(40.0, EIGHTH, beams=beam),
        make_event(60.0, EIGHTH, beams=beam),
    ]
    tuplet = Tuplet(0, 20.0, 60.0, 3, 0, frozenset(events[2:]))

    timing = MeasureTimer(events, [tuplet], Fraction(3, 2), 1.0, may_be_short=False).solve()

    assert timing.warnings == ()
    assert [timing.starts[id(event)] for event in events] == [
        Fraction(0),
        Fraction(1, 4),
        Fraction(1, 2),
        Fraction(5, 6),
        Fraction(7, 6),
    ]


def test_tuplet_marked_on_one_staff_also_shapes_the_other() -> None:
    upper = [make_event(0.0, EIGHTH), make_event(20.0, SIXTEENTH), make_event(30.0, EIGHTH)]
    lower = [
        make_event(0.0, SIXTEENTH, 1),
        make_event(10.0, SIXTEENTH, 1),
        make_event(20.0, SIXTEENTH, 1),
        make_event(30.0, EIGHTH, 1),
    ]
    tuplet = Tuplet(1, 0.0, 20.0, 3, None, frozenset(lower[:3]))

    timing = MeasureTimer(
        [*upper, *lower],
        [tuplet],
        Fraction(1),
        1.0,
        may_be_short=False,
    ).solve()

    assert timing.warnings == ()
    assert timing.starts[id(upper[1])] == timing.starts[id(lower[2])] == Fraction(1, 3)


@pytest.mark.parametrize(
    ("hook_end", "expected_staff", "expected_semitones"),
    [(140.0, 1, 12), (130.0, 0, -12)],
)
def test_octave_line_between_staves_follows_its_hook(
    hook_end: float,
    expected_staff: int,
    expected_semitones: int,
) -> None:
    digit = make_shape(Box(200.0, 132.0, 206.0, 140.0), "8")
    line_y = 135.0
    segments = [
        Segment((208.0, line_y), (240.0, line_y), 0.4),
        Segment((240.0, line_y), (240.0, hook_end), 0.4),
    ]

    shifts = OctaveShiftFinder(make_page([digit], segments)).find([(digit.box, 8)])

    assert [(shift.staff, shift.semitones) for shift in shifts] == [
        (expected_staff, expected_semitones)
    ]


def test_five_without_a_one_is_not_two_octaves() -> None:
    digit = make_shape(Box(200.0, 85.0, 206.0, 93.0), "5")
    line = Segment((208.0, 89.0), (240.0, 89.0), 0.4)

    assert OctaveShiftFinder(make_page([digit], [line])).find([(digit.box, 5)]) == []


@pytest.mark.parametrize(("has_one", "expected_octave"), [(True, 0), (False, 1)])
def test_measure_number_eighteen_does_not_raise_the_clef(
    has_one: bool,
    expected_octave: int,
) -> None:
    eight = replace(make_shape(Box(57.0, 86.0, 61.0, 91.5)), character="8")
    one = replace(make_shape(Box(53.0, 86.0, 56.5, 91.5)), character="1")
    page = make_page([eight, one] if has_one else [eight])

    assert SignatureFinder(page)._clef_octave(CLEF_BOX) == expected_octave


def test_octave_line_stops_before_a_ledger_line_at_another_height() -> None:
    digit = make_shape(Box(200.0, 85.0, 206.0, 93.0), "8")
    segments = [
        Segment((208.0, 87.0), (240.0, 87.0), 0.4),
        Segment((240.0, 87.0), (240.0, 92.0), 0.4),
        Segment((239.0, 95.0), (249.0, 95.0), 0.4),
    ]

    shifts = OctaveShiftFinder(make_page([digit], segments)).find([(digit.box, 8)])

    assert [(shift.x1, shift.semitones) for shift in shifts] == [(240.0, 12)]


def test_notes_in_one_bracket_follow_each_other_despite_a_close_column() -> None:
    lead = Event(0.0, 0, EIGHTH, ())
    run = [make_event(x, SIXTEENTH, beams=frozenset({0})) for x in (4.0, 6.0)]
    last = make_event(8.4, Fraction(3, 2))
    lower_rest = Event(0.0, 1, Fraction(3, 4), ())
    lower = make_event(7.6, Fraction(3, 4), 1)
    events = [lead, *run, last, lower_rest, lower]
    written = WrittenLengths([Tuplet(0, 0.0, 9.0, 5)], 1.0)

    times, _ = _place_blocks(events, written.labelled(events), written, 1.0)

    assert times.starts[id(last)] == Fraction(4, 5)
    assert times.starts[id(lower)] == Fraction(3, 4)


def test_unmarked_triplets_are_spread_between_steady_notes() -> None:
    quick_beams = (frozenset({0}), frozenset({1}))
    quick = [
        make_event(x, SIXTEENTH, beams=quick_beams[index // 4], stem=StemDirection.DOWN)
        for index, x in enumerate((0.1, 1.8, 3.4, 5.1, 6.7, 8.4, 10.0, 11.8))
    ]
    steady = [
        make_event(0.0, EIGHTH, beams=frozenset({2}), position=8),
        make_event(5.0, EIGHTH, beams=frozenset({2}), position=8),
        make_event(9.9, EIGHTH, beams=frozenset({2}), position=8),
        make_event(13.6, EIGHTH, position=8),
    ]
    rest = Event(13.7, 0, EIGHTH, ())
    lower = [
        make_event(0.0, EIGHTH, 1, frozenset({3})),
        make_event(5.1, EIGHTH, 1, frozenset({3})),
        make_event(10.0, SIXTEENTH, 1, frozenset({4})),
        make_event(11.8, SIXTEENTH, 1, frozenset({4})),
        make_event(13.7, EIGHTH, 1, frozenset({4})),
    ]
    events = [*steady, *quick, rest, *lower]

    timing = MeasureTimer(events, [], Fraction(2), 1.0, False).solve()

    assert [timing.starts[id(event)] for event in quick] == [
        Fraction(0),
        Fraction(1, 6),
        Fraction(1, 3),
        Fraction(1, 2),
        Fraction(2, 3),
        Fraction(5, 6),
        Fraction(1),
        Fraction(5, 4),
    ]


def test_ties_from_the_line_above_reach_their_own_notes() -> None:
    heads = tuple(
        NoteHead(Box(100.0, y - 2.5, 106.0, y + 2.5), 0, position, Fraction(4), False)
        for position, y in ((6, 105.0), (4, 110.0))
    )
    tip_y = 110.0 - 0.7 * SPACE
    outline = ((90.0, tip_y), (94.0, tip_y - 2.0), (98.0, tip_y), (94.0, tip_y - 1.2))
    arc = Shape((outline,), Box(90.0, tip_y - 2.0, 98.0, tip_y), True, None)
    notation = SystemNotation(2, SPACE, 50.0, 500.0)
    notation.barlines = [Barline(500.0)]
    notation.events = [Event(100.0, 0, Fraction(4), heads)]

    TieFinder(make_page([arc])).attach(heads, notation)

    assert [head.ends_tie for head in heads] == [False, True]


def test_every_arc_between_two_chords_gets_its_own_pair_of_notes() -> None:
    positions = (10, 8, 7, 4)
    chords = [
        tuple(
            NoteHead(
                Box(x, BASS.y_of(position) - 2.5, x + 6.0, BASS.y_of(position) + 2.5),
                1,
                position,
                Fraction(1),
                False,
            )
            for position in positions
        )
        for x in (100.0, 130.0)
    ]
    arcs: list[Shape] = []
    for tip_y in (BASS.y_of(10) - 5.5, BASS.y_of(8) - 4.0, BASS.y_of(7) + 0.5, BASS.y_of(4) + 5.5):
        outline = ((107.0, tip_y), (118.0, tip_y - 2.5), (129.0, tip_y), (118.0, tip_y - 1.5))
        arcs.append(Shape((outline,), Box(107.0, tip_y - 2.5, 129.0, tip_y), True, None))
    notation = SystemNotation(2, SPACE, 50.0, 500.0)
    notation.barlines = [Barline(500.0)]
    notation.events = [Event(chord[0].box.x0, 1, Fraction(1), chord) for chord in chords]

    TieFinder(make_page(arcs)).attach([*chords[0], *chords[1]], notation)

    assert all(head.starts_tie for head in chords[0])
    assert all(head.ends_tie for head in chords[1])


def test_dot_of_the_next_note_does_not_lengthen_a_flagged_one() -> None:
    first = Box(100.0, 122.5, 106.5, 127.5)
    second = Box(110.0, 125.0, 116.5, 130.0)
    dot = make_shape(Box(118.0, 124.0, 120.0, 126.0))
    page = make_page([])
    page.glyphs = [
        Glyph(make_shape(first), GlyphMatch("noteheadBlack", 1.0, 1.0, 0.0)),
        Glyph(make_shape(second), GlyphMatch("noteheadBlack", 1.0, 1.0, 0.0)),
        Glyph(dot, GlyphMatch("augmentationDot", 1.0, 1.0, 0.0)),
    ]
    dots = DotCounter(page, [])
    heads = [NoteHead(box, 0, 0, Fraction(1), False) for box in (first, second)]

    assert dots.factor_for_heads([heads[0]], flag_edge=114.0) == 1
    assert dots.factor_for_heads([heads[1]]) == Fraction(3, 2)


def test_whole_notes_a_second_apart_are_one_chord() -> None:
    heads = [
        NoteHead(Box(x, 0.0, x + 8.5, 5.0), 0, position, Fraction(4), False)
        for x, position in ((100.0, 5), (108.2, 6), (108.2, 2))
    ]
    page = make_page([])
    events = NoteEventFinder(page, DotCounter(page, [])).find(heads, [], [], [])
    assert [len(event.heads) for event in events] == [3]


def test_thin_eighth_rest_is_recognised() -> None:
    outline = [
        (0.0, 0.34), (0.1, 0.1), (0.31, 0.0), (0.53, 0.1), (0.62, 0.32), (0.58, 0.55),
        (0.83, 0.42), (0.97, 0.15), (1.06, 0.15), (0.62, 1.86), (0.49, 1.86), (0.8, 0.64),
        (0.55, 0.72), (0.28, 0.7), (0.08, 0.58),
    ]
    contour = tuple((100.0 + x * SPACE, 105.0 + y * SPACE) for x, y in outline)
    match = classify_music_glyph(Shape((contour,), bounding_box(contour), True, None), SPACE)
    assert match is not None and match.name == "rest8th"
