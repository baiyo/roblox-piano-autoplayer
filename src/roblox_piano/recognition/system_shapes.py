#stellovate

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from roblox_piano.recognition.geometry import Box
from roblox_piano.recognition.glyph_classifier import GlyphMatch, classify_music_glyph
from roblox_piano.recognition.page_shapes import PageShapes, Shape
from roblox_piano.recognition.staves import RuledLines, System, collect_ruled_lines

LETTER_CONFIDENCE = 0.88
DIGIT_NAME = re.compile(r"^(?:timeSig|tuplet)(\d)$")


@dataclass(frozen=True)
class Glyph:
    shape: Shape
    match: GlyphMatch

    @property
    def box(self) -> Box:
        return self.shape.box

    @property
    def name(self) -> str:
        return self.match.name


@dataclass(frozen=True)
class SystemLimits:
    top: float
    bottom: float
    reach_top: float
    reach_bottom: float


class SystemShapes:
    def __init__(self, page: PageShapes, system: System, limits: SystemLimits) -> None:
        self.system = system
        self.space = system.space
        self.shapes = [
            shape
            for shape in page.shapes
            if limits.reach_top <= shape.box.center_y <= limits.reach_bottom
        ]
        self._limits = limits
        self.segments = [
            segment
            for segment in page.segments
            if limits.reach_top <= segment.box.center_y <= limits.reach_bottom
        ]
        self.rings = [
            ring for ring in page.rings if limits.reach_top <= ring.center_y <= limits.reach_bottom
        ]
        self.lines = self._local_lines(collect_ruled_lines(page, self.space))
        self._used: set[int] = set()
        self.glyphs = self._classify_glyphs()

    def is_own(self, box: Box) -> bool:
        return self._limits.top <= box.center_y < self._limits.bottom

    def is_inside_music(self, box: Box) -> bool:
        staves = self.system.staves
        return staves[0].x0 <= box.center_x <= staves[0].x1

    def use(self, shape: Shape) -> None:
        self._used.add(id(shape))

    def is_used(self, shape: Shape) -> bool:
        return id(shape) in self._used

    def drop_glyphs_inside(self, regions: Sequence[Box]) -> None:
        self.glyphs = [
            glyph
            for glyph in self.glyphs
            if not any(region.contains(glyph.box) for region in regions)
        ]

    def nearest_staff(self, y: float) -> int:
        return min(
            range(len(self.system.staves)),
            key=lambda index: abs(
                y - (self.system.staves[index].top + self.system.staves[index].bottom) / 2
            ),
        )

    def staff_containing(self, y: float, margin: float = 0.0) -> int | None:
        for index, staff in enumerate(self.system.staves):
            if staff.top - margin * self.space <= y <= staff.bottom + margin * self.space:
                return index
        return None

    def touches(self, head: Box, line: Box, end_margin: float = 0.35) -> bool:
        tolerance = 0.2 * self.space
        is_at_edge = (
            abs(line.center_x - head.x1) < tolerance or abs(line.center_x - head.x0) < tolerance
        )
        margin = end_margin * self.space
        return is_at_edge and line.y0 - margin <= head.center_y <= line.y1 + margin

    def _local_lines(self, lines: RuledLines) -> RuledLines:
        top, bottom = self._limits.reach_top, self._limits.reach_bottom
        return RuledLines(
            tuple(line for line in lines.horizontal if top <= line.center_y <= bottom),
            tuple(line for line in lines.vertical if top <= line.center_y <= bottom),
        )

    def _classify_glyphs(self) -> list[Glyph]:
        glyphs: list[Glyph] = []
        for shape in self.shapes:
            match = classify_music_glyph(shape, self.space)
            if match is None:
                continue
            is_letter = shape.character is not None and shape.character.isascii() and shape.character.isalpha()
            if is_letter and match.confidence < LETTER_CONFIDENCE:
                continue
            glyphs.append(Glyph(shape, match))
        return glyphs
