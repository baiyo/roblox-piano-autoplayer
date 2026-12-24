#stellovate

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction

from roblox_piano.recognition.geometry import Box
from roblox_piano.recognition.notation import Accidental, NoteHead
from roblox_piano.recognition.system_shapes import SystemShapes

HEAD_DURATIONS = {
    "noteheadDoubleWhole": Fraction(8),
    "noteheadWhole": Fraction(4),
    "noteheadHalf": Fraction(2),
    "noteheadBlack": Fraction(1),
}
ALTERATIONS = {
    "accidentalFlat": -1,
    "accidentalNatural": 0,
    "accidentalSharp": 1,
    "accidentalDoubleSharp": 2,
    "accidentalDoubleFlat": -2,
}
GRACE_SCALE = 0.82


class HeadFinder:
    def __init__(self, page: SystemShapes) -> None:
        self._page = page
        self._space = page.space

    def find_heads(self) -> list[NoteHead]:
        heads: list[NoteHead] = []
        for glyph in self._page.glyphs:
            duration = HEAD_DURATIONS.get(glyph.name)
            if duration is None or not self._page.is_inside_music(glyph.box):
                continue
            index = self._staff_for_head(glyph.box)
            if index is None:
                continue
            self._page.use(glyph.shape)
            staff = self._page.system.staves[index]
            heads.append(
                NoteHead(
                    glyph.box,
                    index,
                    staff.position_of(glyph.box.center_y),
                    duration,
                    glyph.match.scale < GRACE_SCALE,
                )
            )
        return heads

    def find_accidentals(self, heads: Sequence[NoteHead]) -> list[Accidental]:
        accidentals: list[Accidental] = []
        for glyph in self._page.glyphs:
            alteration = ALTERATIONS.get(glyph.name)
            if alteration is None or not self._page.is_inside_music(glyph.box):
                continue
            y = glyph.box.center_y
            if alteration < 0:
                y = glyph.box.y1 - 0.29 * glyph.box.height
            owners = [
                head
                for head in heads
                if abs(head.box.center_y - y) < 0.3 * self._space
                and -0.1 * self._space < head.box.x0 - glyph.box.x1 < 5 * self._space
            ]
            index = (
                min(owners, key=lambda head: head.box.x0).staff
                if owners
                else self._page.nearest_staff(y)
            )
            position = self._page.system.staves[index].position_of(y)
            if not owners and not -2 <= position <= 10:
                continue
            self._page.use(glyph.shape)
            accidentals.append(Accidental(glyph.box, index, position, alteration))
        return sorted(accidentals, key=lambda accidental: accidental.box.x0)

    def _staff_for_head(self, box: Box) -> int | None:
        choices: list[tuple[float, int]] = []
        for index, staff in enumerate(self._page.system.staves):
            position = staff.position_of(box.center_y)
            needed = [*range(-2, position - 1, -2), *range(10, position + 1, 2)]
            has_ledgers = all(self._has_ledger(box, staff.y_of(line)) for line in needed)
            if has_ledgers:
                distance = max(staff.top - box.center_y, box.center_y - staff.bottom, 0)
                choices.append((distance, index))
        return min(choices)[1] if choices else None

    def _has_ledger(self, head: Box, y: float) -> bool:
        tolerance = 0.2 * self._space
        return any(
            abs(line.center_y - y) < tolerance
            and line.x0 < head.center_x < line.x1
            and line.width < 6 * self._space
            for line in self._page.lines.horizontal
        )
