#stellovate

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction

from roblox_piano.recognition.geometry import Box
from roblox_piano.recognition.notation import Accidental, NoteHead
from roblox_piano.recognition.system_shapes import Glyph, SystemShapes

HEAD_DURATIONS = {
    "noteheadDoubleWhole": Fraction(8),
    "noteheadWhole": Fraction(4),
    "noteheadHalf": Fraction(2),
    "noteheadBlack": Fraction(1),
    "noteheadDoubleWholeSquare": Fraction(8),
    "noteheadLongaUp": Fraction(16),
    "noteheadLongaDown": Fraction(16),
    "noteheadDiamondWhole": Fraction(4),
    "noteheadDiamondHalf": Fraction(2),
    "noteheadDiamondBlack": Fraction(1),
    "noteheadXWhole": Fraction(4),
    "noteheadXHalf": Fraction(2),
    "noteheadXBlack": Fraction(1),
    "noteheadCircleX": Fraction(1),
    "noteheadWholeWithX": Fraction(4),
    "noteheadHalfWithX": Fraction(2),
    "noteheadVoidWithX": Fraction(2),
}
SILENT_HEADS = frozenset(
    {
        "noteheadXWhole",
        "noteheadXHalf",
        "noteheadXBlack",
        "noteheadCircleX",
        "noteheadWholeWithX",
        "noteheadHalfWithX",
        "noteheadVoidWithX",
    }
)
ALTERATIONS = {
    "accidentalFlat": -1,
    "accidentalNatural": 0,
    "accidentalSharp": 1,
    "accidentalDoubleSharp": 2,
    "accidentalDoubleFlat": -2,
}
QUARTER_TONES = {
    "accidentalBuyukMucennebSharp": 1,
    "accidentalBakiyeFlat": 0,
    "accidentalQuarterToneFlatStein": 0,
    "accidentalThreeQuarterTonesFlatZimmermann": -1,
    "accidentalQuarterToneSharpStein": 0,
    "accidentalThreeQuarterTonesSharpStein": 1,
    "accidentalQuarterToneFlatArrowUp": 0,
    "accidentalThreeQuarterTonesFlatArrowDown": -1,
    "accidentalQuarterToneSharpNaturalArrowUp": 0,
    "accidentalQuarterToneFlatNaturalArrowDown": 0,
    "accidentalThreeQuarterTonesSharpArrowUp": 1,
    "accidentalQuarterToneSharpArrowDown": 0,
}
GRACE_SCALE = 0.82
LONGA_HEAD_HEIGHT = 0.6
QUARTER_TONE_WARNING = "a quarter tone was played as the nearest piano key"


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
            box = _head_box(glyph)
            index = self._staff_for_head(box)
            if index is None:
                continue
            self._page.use(glyph.shape)
            staff = self._page.system.staves[index]
            heads.append(
                NoteHead(
                    box,
                    index,
                    staff.position_of(box.center_y),
                    duration,
                    glyph.match.scale < GRACE_SCALE,
                    is_silent=glyph.name in SILENT_HEADS,
                )
            )
        return heads

    def find_accidentals(
        self,
        heads: Sequence[NoteHead],
        warnings: list[str],
    ) -> list[Accidental]:
        accidentals: list[Accidental] = []
        for glyph in self._page.glyphs:
            is_quarter_tone = glyph.name in QUARTER_TONES
            alteration = {**ALTERATIONS, **QUARTER_TONES}.get(glyph.name)
            if alteration is None or not self._page.is_inside_music(glyph.box):
                continue
            y = glyph.box.center_y
            if is_quarter_tone:
                y = glyph.match.anchor_y
            elif alteration < 0:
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
            if is_quarter_tone and QUARTER_TONE_WARNING not in warnings:
                warnings.append(QUARTER_TONE_WARNING)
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


def _head_box(glyph: Glyph) -> Box:
    """A longa is drawn in one piece with its stem, which is not part of the head."""
    if not glyph.name.startswith("noteheadLonga"):
        return glyph.box
    half = LONGA_HEAD_HEIGHT * glyph.box.width / 2
    y = glyph.match.anchor_y
    return Box(glyph.box.x0, y - half, glyph.box.x1, y + half)
