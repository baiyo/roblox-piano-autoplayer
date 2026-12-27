#stellovate

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from fractions import Fraction

from roblox_piano.recognition.beam_shapes import Stem, is_beam_stroke
from roblox_piano.recognition.geometry import Box
from roblox_piano.recognition.notation import Event, StemDirection, Tremolo
from roblox_piano.recognition.system_shapes import SystemShapes

HALF_NOTE = Fraction(2)
MOST_HALVINGS = 5
WHOLE_NOTE_REACH = 4.0


class TremoloFinder:
    def __init__(self, page: SystemShapes) -> None:
        self._page = page
        self._space = page.space

    def find(self, events: Sequence[Event], stems: Sequence[Stem]) -> list[Tremolo]:
        bars = self._loose_strokes()
        tremolos: list[Tremolo] = []
        taken: set[int] = set()
        stemmed = [event for event in events if event.heads and not event.is_grace]
        for first in stemmed:
            if id(first) in taken:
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
            if second is None or second.duration != first.duration:
                continue
            count = self._count_joining_strokes(first, second, bars, stems)
            if count == 0:
                continue
            taken.add(id(second))
            tremolos.append(
                Tremolo(
                    replace(first, duration=first.duration / 2),
                    replace(second, duration=second.duration / 2),
                    Fraction(1, 2**count),
                )
            )
        return tremolos

    def _count_joining_strokes(
        self,
        first: Event,
        second: Event,
        bars: Sequence[Box],
        stems: Sequence[Stem],
    ) -> int:
        """Beams never join half notes, so beams between them are the strokes of a tremolo."""
        if first.beams or second.beams:
            is_half = all(head.base_duration == HALF_NOTE for head in (*first.heads, *second.heads))
            return len(first.beams) if is_half and first.beams == second.beams else 0
        if first.stem is StemDirection.NONE:
            left, right = first.heads[0].box.x1, second.heads[0].box.x0
            if self._has_barline_between(left, right):
                return 0
            heads = [head.box for head in (*first.heads, *second.heads)]
            reach = WHOLE_NOTE_REACH * self._space
            top = min(box.y0 for box in heads) - reach
            bottom = max(box.y1 for box in heads) + reach
        else:
            left, right = first.stem_x, second.stem_x
            spans = [stem.line for stem in stems if set(stem.heads) & {*first.heads, *second.heads}]
            top = min((line.y0 for line in spans), default=0.0)
            bottom = max((line.y1 for line in spans), default=0.0)
        return sum(
            left < bar.x0
            and bar.x1 < right
            and bar.width > 0.3 * (right - left)
            and top <= bar.center_y <= bottom
            for bar in bars
        )

    def _has_barline_between(self, left: float, right: float) -> bool:
        staff = self._page.system.staves[0]
        return any(
            left < line.center_x < right
            and line.y0 < staff.top + 0.3 * self._space
            and line.y1 > staff.bottom - 0.3 * self._space
            for line in self._page.lines.vertical
        )

    def find_repeated_notes(self, events: Sequence[Event], stems: Sequence[Stem]) -> None:
        """Strokes through one stem, or over a whole note, repeat that note quickly."""
        strokes = [box for box in self._loose_strokes() if box.width < 2 * self._space]
        for event in events:
            if not event.heads or event.is_grace:
                continue
            own = [stroke for stroke in strokes if self._belongs_to(stroke, event, stems)]
            if not own:
                continue
            flags = 0
            length = event.duration
            while length < 1:
                length *= 2
                flags += 1
            for head in event.heads:
                head.tremolo_strokes = min(len(own) + flags, MOST_HALVINGS)

    def _loose_strokes(self) -> list[Box]:
        return [
            shape.box
            for shape in self._page.shapes
            if not self._page.is_used(shape) and is_beam_stroke(shape, self._space)
        ]

    def _belongs_to(self, stroke: Box, event: Event, stems: Sequence[Stem]) -> bool:
        tolerance = 0.35 * self._space
        stem = next((stem for stem in stems if set(stem.heads) & set(event.heads)), None)
        if stem is not None:
            margin = 0.6 * self._space
            is_on_stem = stem.line.y0 - margin < stroke.center_y < stem.line.y1 + margin
            return is_on_stem and abs(stroke.center_x - stem.x) < tolerance
        top = min(head.box.y0 for head in event.heads)
        bottom = max(head.box.y1 for head in event.heads)
        distance = max(top - stroke.center_y, stroke.center_y - bottom)
        is_centered = abs(stroke.center_x - event.heads[0].box.center_x) < tolerance
        return is_centered and 0 < distance < WHOLE_NOTE_REACH * self._space
