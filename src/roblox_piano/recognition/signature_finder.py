#stellovate

from __future__ import annotations

from fractions import Fraction

from roblox_piano.recognition.geometry import Box
from roblox_piano.recognition.notation import Clef, TimeSignature
from roblox_piano.recognition.page_shapes import Shape
from roblox_piano.recognition.system_shapes import DIGIT_NAME, SystemShapes

CLEF_REFERENCE_STEPS = {"gClef": 32, "fClef": 24, "cClef": 28}


class SignatureFinder:
    def __init__(self, page: SystemShapes) -> None:
        self._page = page
        self._space = page.space

    def find_clefs(self) -> list[Clef]:
        clefs: list[Clef] = []
        for glyph in self._page.glyphs:
            step = CLEF_REFERENCE_STEPS.get(glyph.name)
            index = self._page.staff_containing(glyph.box.center_y, 0.5)
            if step is None or index is None:
                continue
            self._page.use(glyph.shape)
            octave = self._clef_octave(glyph.box)
            staff = self._page.system.staves[index]
            position = staff.position_of(glyph.match.anchor_y)
            clefs.append(Clef(glyph.box.x0, index, step + 7 * octave, position))
        return sorted(clefs, key=lambda clef: clef.x)

    def _clef_octave(self, clef: Box) -> int:
        for glyph in self._page.glyphs:
            digit = DIGIT_NAME.match(glyph.name)
            is_centered = abs(glyph.box.center_x - clef.center_x) < self._space
            if digit is None or digit.group(1) != "8" or not is_centered:
                continue
            if self._is_part_of_number(glyph.box):
                continue
            if 0 <= glyph.box.y0 - clef.y1 + 0.5 * self._space < 1.5 * self._space:
                self._page.use(glyph.shape)
                return -1
            if 0 <= clef.y0 - glyph.box.y1 + 0.5 * self._space < 1.5 * self._space:
                self._page.use(glyph.shape)
                return 1
        return 0

    def _is_part_of_number(self, digit: Box) -> bool:
        return any(
            0.7 * digit.height < shape.box.height < 1.3 * digit.height
            and abs(shape.box.center_y - digit.center_y) < 0.2 * self._space
            and 0.2 * self._space < abs(shape.box.center_x - digit.center_x) < 1.3 * self._space
            for shape in self._page.shapes
        )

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
