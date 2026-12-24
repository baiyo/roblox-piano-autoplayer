#stellovate

from __future__ import annotations

from fractions import Fraction

import pytest

from roblox_piano.recognition.geometry import Box
from roblox_piano.recognition.glyph_classifier import GlyphMatch
from roblox_piano.recognition.notation import Event, NoteHead, StemDirection, Tuplet
from roblox_piano.recognition.page_shapes import PageShapes, Segment, Shape
from roblox_piano.recognition.rhythm import MeasureTimer
from roblox_piano.recognition.staves import Staff, System
from roblox_piano.recognition.symbol_finder import Glyph, SymbolFinder, SystemLimits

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
) -> Event:
    head = NoteHead(Box(x, 0.0, x + 1.0, 1.0), staff, 0, duration, False)
    return Event(x, staff, duration, (head,), StemDirection.UP, beams)


def make_shape(box: Box, character: str | None = None) -> Shape:
    corners = ((box.x0, box.y0), (box.x1, box.y0), (box.x1, box.y1), (box.x0, box.y1))
    return Shape((corners,), box, False, character)


def make_finder(shapes: list[Shape], segments: list[Segment] | None = None) -> SymbolFinder:
    page = PageShapes(tuple(shapes), tuple(segments or []), 600.0, 800.0)
    return SymbolFinder(page, System((TREBLE, BASS)), SystemLimits(60.0, 220.0, 20.0, 260.0))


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

    shifts = make_finder([digit], segments)._find_octave_shifts([(digit.box, 8)])

    assert [(shift.staff, shift.semitones) for shift in shifts] == [
        (expected_staff, expected_semitones)
    ]


def test_five_without_a_one_is_not_two_octaves() -> None:
    digit = make_shape(Box(200.0, 85.0, 206.0, 93.0), "5")
    line = Segment((208.0, 89.0), (240.0, 89.0), 0.4)

    assert make_finder([digit], [line])._find_octave_shifts([(digit.box, 5)]) == []


@pytest.mark.parametrize(("has_one", "expected_octave"), [(True, 0), (False, 1)])
def test_measure_number_eighteen_does_not_raise_the_clef(
    has_one: bool,
    expected_octave: int,
) -> None:
    eight = make_shape(Box(57.0, 86.0, 61.0, 91.5))
    one = make_shape(Box(53.0, 86.0, 56.5, 91.5))
    finder = make_finder([eight, one] if has_one else [eight])
    finder._glyphs = [Glyph(eight, GlyphMatch("timeSig8", 1.0, 1.0, 0.0))]

    assert finder._clef_octave(CLEF_BOX) == expected_octave
