#stellovate

from __future__ import annotations

import re
from collections.abc import Sequence

from roblox_piano.recognition.geometry import Box
from roblox_piano.recognition.glyph_classifier import classify_music_glyph
from roblox_piano.recognition.notation import NavigationKind, NavigationMark
from roblox_piano.recognition.page_shapes import Shape
from roblox_piano.recognition.text_marks import TextLine

SIGNS = {"segno": NavigationKind.SEGNO, "coda": NavigationKind.CODA}
WORDS = (
    (re.compile(r"^(d[.o?]?s[.o?]?|dalsegno)(al.*)?$", re.I), NavigationKind.DAL_SEGNO),
    (re.compile(r"^(d[.o?]?c[.o]|d[.o?]?c[.o?]?al.*|dacapo.*)$", re.I), NavigationKind.DA_CAPO),
    (re.compile(r"^DC$"), NavigationKind.DA_CAPO),
    (re.compile(r"^.ocoda$", re.I), NavigationKind.TO_CODA),
    (re.compile(r"^coda$", re.I), NavigationKind.CODA),
    (re.compile(r"^fine$", re.I), NavigationKind.FINE),
)
SIGN_GAP = 3.0
SIGN_REACH = 9.0


def find_navigation_signs(
    shapes: Sequence[Shape],
    staff_top: float,
    space: float,
) -> list[tuple[Shape, NavigationMark]]:
    signs: list[tuple[Shape, NavigationMark]] = []
    for shape in shapes:
        if not staff_top - SIGN_REACH * space < shape.box.center_y < staff_top:
            continue
        match = classify_music_glyph(shape, space, "navigation")
        if match is not None:
            signs.append((shape, NavigationMark(SIGNS[match.name], shape.box)))
    return signs


def interpret_navigation(line: TextLine) -> NavigationMark | None:
    compact = re.sub(r"[^A-Za-z?.]", "", line.text)
    for pattern, kind in WORDS:
        if pattern.search(compact):
            return NavigationMark(kind, line.box)
    return None


def join_words_and_signs(
    words: Sequence[NavigationMark],
    signs: Sequence[NavigationMark],
    space: float,
) -> list[NavigationMark]:
    """A sign beside words, as in "To (coda sign)", belongs to those words."""
    lone = [
        sign
        for sign in signs
        if not any(_is_beside(word.box, sign.box, space) for word in words)
    ]
    return [*words, *lone]


def _is_beside(word: Box, sign: Box, space: float) -> bool:
    gap = max(sign.x0 - word.x1, word.x0 - sign.x1)
    return gap < SIGN_GAP * space and word.y0 < sign.center_y < word.y1
