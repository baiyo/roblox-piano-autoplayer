#stellovate

from __future__ import annotations

import pytest

from roblox_piano.recognition.geometry import Box
from roblox_piano.recognition.notation import NoteHead
from roblox_piano.recognition.octave_shift_finder import OctaveShiftFinder
from roblox_piano.recognition.page_shapes import PageShapes, Segment
from roblox_piano.recognition.staves import Staff, System
from roblox_piano.recognition.stem_finder import StemFinder
from roblox_piano.recognition.system_shapes import SystemLimits, SystemShapes

SPACE = 5.0
TREBLE = Staff(50.0, 500.0, 100.0, SPACE)
BASS = Staff(50.0, 500.0, 160.0, SPACE)


def make_page(segments: list[Segment]) -> SystemShapes:
    page = PageShapes((), tuple(segments), 600.0, 800.0)
    return SystemShapes(page, System((TREBLE, BASS)), SystemLimits(60.0, 220.0, 20.0, 260.0))


@pytest.mark.parametrize("neighbour_x", [195.5, 207.0])
def test_eight_inside_a_longer_number_is_not_an_octave_sign(neighbour_x: float) -> None:
    page = make_page([Segment((213.0, 84.0), (260.0, 84.0), 0.4)])
    eight = Box(200.0, 80.0, 204.5, 87.0)
    neighbour = Box(neighbour_x, 80.0, neighbour_x + 4.0, 87.0)

    assert len(OctaveShiftFinder(page).find([(eight, 8)])) == 1
    assert OctaveShiftFinder(page).find([(eight, 8), (neighbour, 1)]) == []


@pytest.mark.parametrize(("x", "shift_count"), [(47.0, 0), (50.0, 0), (56.0, 0), (66.0, 1)])
def test_eight_at_the_left_edge_of_the_staff_is_a_bar_number(x: float, shift_count: int) -> None:
    page = make_page([Segment((x + 13.0, 84.0), (460.0, 84.0), 0.4)])

    assert len(OctaveShiftFinder(page).find([(Box(x, 80.0, x + 4.5, 87.0), 8)])) == shift_count


@pytest.mark.parametrize(("line_y", "stem_count"), [(197.0, 0), (208.0, 1)])
def test_end_of_a_pedal_line_is_not_a_stem(line_y: float, stem_count: int) -> None:
    head = NoteHead(Box(200.0, 188.0, 206.0, 193.0), 1, -6, None, False)
    page = make_page(
        [
            Segment((200.2, 190.5), (200.2, line_y), 0.4),
            Segment((200.2, line_y), (260.0, line_y), 0.4),
        ]
    )

    assert len(StemFinder(page).find_stems([head], [])) == stem_count
