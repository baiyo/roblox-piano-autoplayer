#stellovate

from __future__ import annotations

import math
from collections.abc import Sequence

from roblox_piano.recognition.geometry import Box, polygon_area
from roblox_piano.recognition.notation import Event, StemDirection
from roblox_piano.recognition.page_shapes import Shape
from roblox_piano.recognition.system_shapes import SystemShapes

STEM_REACH = 6.0
THICKEST_STROKE = 0.25
SMALLEST_SIZE = 0.35
LARGEST_SIZE = 3.0


class GraceSlashFinder:
    """A stroke through the stem tells a quick grace note from one that leans on its main note."""

    def __init__(self, page: SystemShapes) -> None:
        self._page = page
        self._space = page.space

    def find(self, events: Sequence[Event]) -> None:
        strokes = [segment.box for segment in self._page.segments if self._is_diagonal(segment.box)]
        strokes.extend(
            shape.box
            for shape in self._page.shapes
            if self._is_diagonal(shape.box) and self._is_thin(shape)
        )
        for event in events:
            if event.is_grace and any(self._crosses_stem(stroke, event) for stroke in strokes):
                for head in event.heads:
                    head.has_slash = True

    def _is_diagonal(self, box: Box) -> bool:
        smallest, largest = SMALLEST_SIZE * self._space, LARGEST_SIZE * self._space
        return smallest < box.width < largest and smallest < box.height < largest

    def _is_thin(self, shape: Shape) -> bool:
        length = math.hypot(shape.box.width, shape.box.height)
        return polygon_area(shape.contours[0]) / length < THICKEST_STROKE * self._space

    def _crosses_stem(self, stroke: Box, event: Event) -> bool:
        if event.stem is StemDirection.NONE:
            return False
        margin = 0.1 * self._space
        if not stroke.x0 + margin < event.stem_x < stroke.x1 - margin:
            return False
        reach = STEM_REACH * self._space
        if event.stem is StemDirection.UP:
            head_y = min(head.box.y0 for head in event.heads)
            return head_y - reach < stroke.center_y < head_y
        head_y = max(head.box.y1 for head in event.heads)
        return head_y < stroke.center_y < head_y + reach
