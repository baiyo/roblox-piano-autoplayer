#stellovate

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction

from roblox_piano.recognition.beam_shapes import Stem
from roblox_piano.recognition.geometry import Box
from roblox_piano.recognition.head_finder import HEAD_DURATIONS
from roblox_piano.recognition.notation import NoteHead, StemDirection
from roblox_piano.recognition.system_shapes import SystemShapes

DOT_REACH = 0.7


class DotCounter:
    def __init__(self, page: SystemShapes, stems: Sequence[Stem]) -> None:
        self._page = page
        self._space = page.space
        self._stems = stems

    def factor_for_heads(self, heads: Sequence[NoteHead], flag_edge: float = 0.0) -> Fraction:
        right = max(flag_edge, *(head.box.x1 for head in heads))
        count = 0
        for head in heads:
            count = max(count, self._count_dots(head.box, right))
        return _lengthening(count)

    def factor_beside(self, rest: Box, right: float) -> Fraction:
        return _lengthening(self._count_dots(rest, right))

    def _count_dots(self, anchor: Box, right: float) -> int:
        right = self._column_edge(anchor, right)
        dots = [
            glyph.box
            for glyph in self._page.glyphs
            if glyph.name == "augmentationDot"
            and not self._page.is_used(glyph.shape)
            and glyph.box.x0 > anchor.x1
            and glyph.box.x0 < right + 3 * self._space
            and abs(glyph.box.center_y - anchor.center_y) < DOT_REACH * self._space
            and not self._is_articulation(glyph.box)
            and not self._belongs_to_later_head(glyph.box, anchor)
        ]
        dots.sort(key=lambda box: box.x0)
        count = 0
        edge = right + 0.9 * self._space
        previous_x = float("-inf")
        for dot in dots:
            if dot.x0 - previous_x < 0.2 * self._space:
                continue
            if dot.x0 > edge:
                break
            previous_x = dot.x0
            count += 1
            edge = dot.x1 + 0.6 * self._space
        return min(count, 3)

    def _column_edge(self, anchor: Box, right: float) -> float:
        members = [
            glyph.box.x1
            for glyph in self._page.glyphs
            if (glyph.name in HEAD_DURATIONS or glyph.name.startswith("flag"))
            and anchor.x0 - 1.5 * self._space < glyph.box.x0 <= right + 0.1 * self._space
            and abs(glyph.box.center_y - anchor.center_y) < 8 * self._space
        ]
        return max([right, *members])

    def _belongs_to_later_head(self, dot: Box, anchor: Box) -> bool:
        anchor_gap = abs(anchor.center_y - dot.center_y)
        for glyph in self._page.glyphs:
            head = glyph.box
            if glyph.name not in HEAD_DURATIONS or head.x1 >= dot.x0:
                continue
            gap = abs(head.center_y - dot.center_y)
            is_next_column = head.x0 > anchor.x1 + 0.3 * self._space
            if is_next_column and gap < DOT_REACH * self._space:
                return True
            if head.x0 > anchor.x0 + 0.5 * self._space and gap <= anchor_gap + 0.1 * self._space:
                return True
        return False

    def _is_articulation(self, dot: Box) -> bool:
        return any(
            glyph.name in HEAD_DURATIONS
            and abs(glyph.box.center_x - dot.center_x) < 0.35 * self._space
            and abs(glyph.box.center_y - dot.center_y) < 2 * self._space
            and not self._is_on_stem_side(dot, glyph.box)
            for glyph in self._page.glyphs
        )

    def _is_on_stem_side(self, dot: Box, head: Box) -> bool:
        return any(
            (stem.direction is StemDirection.UP) == (dot.center_y < head.center_y)
            for stem in self._stems
            if any(
                abs(member.box.x0 - head.x0) + abs(member.box.y0 - head.y0) < 0.1 * self._space
                for member in stem.heads
            )
        )


def _lengthening(dots: int) -> Fraction:
    return Fraction(2 ** (dots + 1) - 1, 2**dots)
