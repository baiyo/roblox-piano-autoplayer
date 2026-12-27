#stellovate

from __future__ import annotations

from collections.abc import Sequence

from roblox_piano.recognition.beam_shapes import Stem, beam_height, is_beam_stroke
from roblox_piano.recognition.notation import Barline, NoteHead, StemDirection
from roblox_piano.recognition.page_shapes import Shape
from roblox_piano.recognition.pedal_hooks import is_pedal_hook
from roblox_piano.recognition.stem_owners import drop_neighbour_heads
from roblox_piano.recognition.system_shapes import SystemShapes

NOTE_MARGIN = 0.35
CROSS_MARGIN = 0.75  # The stem of a cross starts at one of its tips.


class StemFinder:
    def __init__(self, page: SystemShapes) -> None:
        self._page = page
        self._space = page.space

    def find_stems(self, heads: Sequence[NoteHead], barlines: Sequence[Barline]) -> list[Stem]:
        stems: list[Stem] = []
        floor = self._page.system.staves[-1].bottom
        for line in self._page.lines.vertical:
            if line.height < 1.2 * self._space or line.width > 0.4 * self._space:
                continue
            if is_pedal_hook(line, self._page.lines.horizontal, floor, self._space):
                continue
            attached = tuple(
                head
                for head in heads
                if self._page.touches(head.box, line, CROSS_MARGIN if head.is_silent else NOTE_MARGIN)
            )
            if not attached:
                continue
            above = min(head.box.center_y for head in attached) - line.y0
            below = line.y1 - max(head.box.center_y for head in attached)
            direction = StemDirection.UP if above > below else StemDirection.DOWN
            stems.append(Stem(line, attached, direction))
        return drop_neighbour_heads(stems)

    def find_beams(self, stems: Sequence[Stem]) -> list[Shape]:
        beams: list[Shape] = []
        for shape in self._page.shapes:
            if self._page.is_used(shape) or not is_beam_stroke(shape, self._space):
                continue
            is_tremolo = shape.box.width < 2 * self._space and any(
                abs(stem.x - shape.box.center_x) < 0.25 * self._space
                and stem.line.y0 < shape.box.center_y < stem.line.y1
                for stem in stems
            )
            if not is_tremolo and any(beam_height(shape, stem, self._space) is not None for stem in stems):
                self._page.use(shape)
                beams.append(shape)
        return beams
