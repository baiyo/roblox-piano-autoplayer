#stellovate

from __future__ import annotations

from fractions import Fraction

from roblox_piano.recognition.geometry import Box, bounding_box
from roblox_piano.recognition.loose_digits import join_digits, read_loose_digits
from roblox_piano.recognition.notation import Clef, TimeSignature
from roblox_piano.recognition.page_shapes import Shape
from roblox_piano.recognition.system_shapes import DIGIT_NAME, Glyph, SystemShapes

CLEF_REFERENCE_STEPS = {"gClef": 32, "fClef": 24, "cClef": 28}
JOINED_OCTAVES = {"8vb": -1, "8va": 1, "15mb": -2, "15ma": 2}
NUMBER_HEIGHT = 1.3
OCTAVE_NUMBERS = {8: 1, 15: 2}
PERCUSSION_REACH = 4.0
PERCUSSION_CLEF = "unpitchedPercussionClef2"


class SignatureFinder:
    def __init__(self, page: SystemShapes) -> None:
        self._page = page
        self._space = page.space
        self._numbers = join_digits(read_loose_digits(page), page.space)

    def find_clefs(self) -> list[Clef]:
        clefs: list[Clef] = []
        for glyph in self._page.glyphs:
            family, joined_octave = _clef_name(glyph.name)
            step = CLEF_REFERENCE_STEPS.get(family)
            index = self._page.staff_containing(glyph.box.center_y, 0.5)
            if step is None or index is None:
                continue
            self._page.use(glyph.shape)
            if joined_octave:
                octave = _printed_octave(glyph, self._space)
            else:
                octave = self._clef_octave(glyph.box)
            staff = self._page.system.staves[index]
            position = staff.position_of(glyph.match.anchor_y)
            clefs.append(Clef(glyph.box.x0, index, step + 7 * octave, position))
        clefs.extend(self._percussion_clefs())
        return sorted(clefs, key=lambda clef: clef.x)

    def _percussion_clefs(self) -> list[Clef]:
        """Two thick upright bars, or a tall box, stand where the notes have no pitch."""
        clefs: list[Clef] = []
        for index, staff in enumerate(self._page.system.staves):
            own = [
                glyph
                for glyph in self._page.glyphs
                if glyph.box.x1 < staff.x0 + PERCUSSION_REACH * self._space
                and staff.top - 0.5 * self._space < glyph.box.y0
                and glyph.box.y1 < staff.bottom + 0.5 * self._space
            ]
            bars = [glyph for glyph in own if glyph.name == "restLonga"]
            boxes = [glyph for glyph in own if glyph.name == PERCUSSION_CLEF]
            found = boxes or (bars if len(bars) == 2 else [])
            if found:
                for glyph in found:
                    self._page.use(glyph.shape)
                clefs.append(Clef(found[0].box.x0, index, 32, 2, is_percussion=True))
        return clefs

    def _clef_octave(self, clef: Box) -> int:
        """A small 8 or 15 below or above a clef moves it by one or two octaves."""
        for box, number in self._numbers:
            if number not in OCTAVE_NUMBERS or abs(box.center_x - clef.center_x) > self._space:
                continue
            if -0.5 * self._space < box.y0 - clef.y1 < self._space:
                self._use_number(box)
                return -OCTAVE_NUMBERS[number]
            if -0.5 * self._space < clef.y0 - box.y1 < 0.6 * self._space:
                self._use_number(box)
                return OCTAVE_NUMBERS[number]
        return 0

    def _use_number(self, number: Box) -> None:
        for shape in self._page.shapes:
            if number.contains(shape.box):
                self._page.use(shape)

    def find_time_signatures(self) -> list[TimeSignature]:
        signatures: list[TimeSignature] = []
        for staff in self._page.system.staves:
            upper: list[tuple[Box, str, Shape]] = []
            lower: list[tuple[Box, str, Shape]] = []
            for glyph in self._page.glyphs:
                if glyph.name in ("timeSigCommon", "timeSigCutCommon"):
                    if abs(glyph.box.center_y - (staff.top + 2 * staff.space)) < 0.4 * staff.space:
                        self._page.use(glyph.shape)
                        signatures.append(TimeSignature(glyph.box.x0, Fraction(4)))
                    continue
                digit = DIGIT_NAME.match(glyph.name)
                if digit is None or not 1.6 <= glyph.box.height / staff.space <= 2.4:
                    continue
                offset = (glyph.box.center_y - staff.top) / staff.space
                if abs(offset - 1) < 0.3:
                    upper.append((glyph.box, digit.group(1), glyph.shape))
                elif abs(offset - 3) < 0.3:
                    lower.append((glyph.box, digit.group(1), glyph.shape))
            signatures.extend(self._pair_time_digits(upper, lower))
        return sorted(signatures, key=lambda signature: signature.x)

    def _pair_time_digits(
        self,
        upper: list[tuple[Box, str, Shape]],
        lower: list[tuple[Box, str, Shape]],
    ) -> list[TimeSignature]:
        signatures: list[TimeSignature] = []
        numerators = self._join_digits(upper)
        for bottom_box, bottom_text, bottom_shapes in self._join_digits(lower):
            for top_box, top_text, top_shapes in numerators:
                if abs(top_box.center_x - bottom_box.center_x) > self._space:
                    continue
                if int(bottom_text) not in (1, 2, 4, 8, 16, 32) or int(top_text) == 0:
                    continue
                for shape in (*bottom_shapes, *top_shapes):
                    self._page.use(shape)
                quarters = Fraction(4 * int(top_text), int(bottom_text))
                signatures.append(TimeSignature(min(top_box.x0, bottom_box.x0), quarters))
        return signatures

    def _join_digits(
        self,
        digits: list[tuple[Box, str, Shape]],
    ) -> list[tuple[Box, str, list[Shape]]]:
        joined: list[tuple[Box, str, list[Shape]]] = []
        for box, text, shape in sorted(digits, key=lambda item: item[0].x0):
            if joined and box.x0 - joined[-1][0].x1 < 0.6 * self._space:
                last_box, last_text, shapes = joined[-1]
                merged = Box(last_box.x0, last_box.y0, box.x1, last_box.y1)
                joined[-1] = (merged, last_text + text, [*shapes, shape])
            else:
                joined.append((box, text, [shape]))
        return joined


def _printed_octave(clef: Glyph, space: float) -> int:
    """An 8 has holes and a 15 has none, which tells them apart at any size."""
    _, octaves = _clef_name(clef.name)
    reach = NUMBER_HEIGHT * space * clef.match.scale
    holes = [bounding_box(contour) for contour in clef.shape.contours[1:]]
    is_eight = any(
        clef.box.y1 - hole.center_y < reach if octaves < 0 else hole.center_y - clef.box.y0 < reach
        for hole in holes
    )
    return (1 if octaves > 0 else -1) * (1 if is_eight else 2)


def _clef_name(name: str) -> tuple[str, int]:
    """Some fonts draw the clef and its 8 or 15 as one shape."""
    for suffix, octaves in JOINED_OCTAVES.items():
        if name.endswith(suffix):
            return name.removesuffix(suffix), octaves
    return name, 0
