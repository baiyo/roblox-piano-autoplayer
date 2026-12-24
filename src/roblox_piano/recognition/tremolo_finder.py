#stellovate

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from fractions import Fraction

from roblox_piano.recognition.beam_shapes import Stem, is_beam_stroke
from roblox_piano.recognition.notation import Event, StemDirection, Tremolo
from roblox_piano.recognition.system_shapes import SystemShapes


class TremoloFinder:
    def __init__(self, page: SystemShapes) -> None:
        self._page = page
        self._space = page.space

    def find(self, events: Sequence[Event], stems: Sequence[Stem]) -> list[Tremolo]:
        bars = [
            shape.box
            for shape in self._page.shapes
            if not self._page.is_used(shape) and is_beam_stroke(shape, self._space)
        ]
        tremolos: list[Tremolo] = []
        taken: set[int] = set()
        stemmed = [event for event in events if event.heads and not event.is_grace]
        for first in stemmed:
            if first.stem is StemDirection.NONE or first.beams or id(first) in taken:
                continue
            second = next(
                (
                    event
                    for event in stemmed
                    if event.staff == first.staff
                    and event.stem is first.stem
                    and event.x > first.x
                ),
                None,
            )
            if second is None or second.beams or second.duration != first.duration:
                continue
            left, right = first.stem_x, second.stem_x
            spans = [stem.line for stem in stems if set(stem.heads) & {*first.heads, *second.heads}]
            top = min((line.y0 for line in spans), default=0.0)
            bottom = max((line.y1 for line in spans), default=0.0)
            strokes = [
                box
                for box in bars
                if left < box.x0
                and box.x1 < right
                and box.width > 0.3 * (right - left)
                and top <= box.center_y <= bottom
            ]
            if not strokes:
                continue
            taken.add(id(second))
            tremolos.append(
                Tremolo(
                    replace(first, duration=first.duration / 2),
                    replace(second, duration=second.duration / 2),
                    Fraction(1, 2 ** len(strokes)),
                )
            )
        return tremolos
