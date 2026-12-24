#stellovate

from __future__ import annotations

from dataclasses import dataclass

from roblox_piano.recognition.geometry import Box, polygon_area, row_crossings
from roblox_piano.recognition.notation import NoteHead, StemDirection
from roblox_piano.recognition.page_shapes import Shape


@dataclass(frozen=True)
class Stem:
    line: Box
    heads: tuple[NoteHead, ...]
    direction: StemDirection

    @property
    def x(self) -> float:
        return self.line.center_x

    @property
    def free_end(self) -> float:
        return self.line.y0 if self.direction is StemDirection.UP else self.line.y1


def is_beam_stroke(shape: Shape, space: float) -> bool:
    if len(shape.contours) != 1 or shape.is_curved or len(shape.contours[0]) > 9:
        return False
    if shape.box.width < 0.6 * space:
        return False
    return 0.2 <= polygon_area(shape.contours[0]) / shape.box.width / space <= 0.8


def beam_height(beam: Shape, stem: Stem, space: float) -> float | None:
    margin = 0.25 * space
    if not beam.box.x0 - margin <= stem.x <= beam.box.x1 + margin:
        return None
    inset = min(0.05 * space, beam.box.width / 4)
    x = min(max(stem.x, beam.box.x0 + inset), beam.box.x1 - inset)
    flipped = [(point[1], point[0]) for point in beam.contours[0]]
    crossings = [crossing for crossing, _ in row_crossings(flipped, x)]
    if not crossings:
        return None
    height = (min(crossings) + max(crossings)) / 2
    reach = 0.6 * space
    if not stem.line.y0 - reach <= height <= stem.line.y1 + reach:
        return None
    return height
