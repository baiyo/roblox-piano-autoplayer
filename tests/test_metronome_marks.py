#stellovate

from __future__ import annotations

import pytest

from roblox_piano.recognition import text_marks
from roblox_piano.recognition.geometry import Box
from roblox_piano.recognition.glyph_classifier import GlyphMatch
from roblox_piano.recognition.page_shapes import Shape
from roblox_piano.recognition.text_marks import find_metronome_marks

SPACE = 5.0


def make_shape(box: Box, character: str | None = None) -> Shape:
    corners = ((box.x0, box.y0), (box.x1, box.y0), (box.x1, box.y1), (box.x0, box.y1))
    return Shape((corners,), box, False, character)


@pytest.mark.parametrize(
    ("dot", "bpm"),
    [
        (Box(107.0, 106.0, 109.0, 108.0), 192.0),
        (Box(104.0, 114.0, 106.0, 116.0), 128.0),
    ],
)
def test_only_a_dot_beside_the_note_lengthens_the_beat(
    monkeypatch: pytest.MonkeyPatch,
    dot: Box,
    bpm: float,
) -> None:
    note = make_shape(Box(100.0, 95.0, 106.0, 110.0))
    dot_shape = make_shape(dot)
    names = {id(note): "noteQuarterUp", id(dot_shape): "augmentationDot"}

    def classify(shape: Shape, _space: float) -> GlyphMatch | None:
        name = names.get(id(shape))
        return GlyphMatch(name, 1.0, 1.0, 0.0) if name else None

    monkeypatch.setattr(text_marks, "classify_music_glyph", classify)
    digits = [
        make_shape(Box(118.0 + 5 * index, 101.0, 122.0 + 5 * index, 109.0), digit)
        for index, digit in enumerate("128")
    ]
    equals = make_shape(Box(110.0, 103.0, 115.0, 106.0), "=")

    marks = find_metronome_marks([note, dot_shape, equals, *digits], SPACE)

    assert [mark.mark.quarter_bpm for mark in marks] == [bpm]
