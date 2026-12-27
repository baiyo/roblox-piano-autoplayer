#stellovate

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction

from roblox_piano.recognition.beam_shapes import Stem, beam_height
from roblox_piano.recognition.geometry import Box, polygon_area
from roblox_piano.recognition.loose_digits import join_digits
from roblox_piano.recognition.notation import Event, Tuplet
from roblox_piano.recognition.page_shapes import Shape
from roblox_piano.recognition.system_shapes import SystemShapes

BEAMED_UNITS = (1, 2, 4, 8, 16, 32)
TUPLET_COUNTS = frozenset({2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15})


class TupletFinder:
    def __init__(self, page: SystemShapes) -> None:
        self._page = page
        self._space = page.space

    def find(
        self,
        digits: Sequence[tuple[Box, int]],
        beams: Sequence[Shape],
        stems: Sequence[Stem],
        events: Sequence[Event],
    ) -> list[Tuplet]:
        tuplets: list[Tuplet] = []
        for box, count in join_digits(digits, self._space):
            if count not in TUPLET_COUNTS:
                continue
            bracket = self._tuplet_bracket(box)
            if bracket is not None:
                staff = self._staff_of_span(bracket, box, stems)
                tuplets.append(Tuplet(staff, bracket[0], bracket[1], count))
                continue
            run = self._beamed_run_at_digit(box, count, beams, events)
            if run is not None:
                tuplets.append(
                    Tuplet(run[0].staff, run[0].x, run[-1].x, count, members=frozenset(run))
                )
                continue
            beam_index = self._beam_under_digit(box, beams)
            if beam_index is None:
                continue
            beam = beams[beam_index]
            members = [stem for stem in stems if beam_height(beam, stem, self._space) is not None]
            if len(members) > 1:
                staff = members[0].heads[0].staff
                tuplets.append(Tuplet(staff, beam.box.x0, beam.box.x1, count, beam_index))
        return tuplets

    def _beamed_run_at_digit(
        self,
        digit: Box,
        count: int,
        beams: Sequence[Shape],
        events: Sequence[Event],
    ) -> list[Event] | None:
        near = {
            index
            for index, beam in enumerate(beams)
            if beam.box.x0 - self._space < digit.center_x < beam.box.x1 + self._space
            and max(beam.box.y0 - digit.y1, digit.y0 - beam.box.y1) < 2 * self._space
        }
        members = [event for event in events if near & event.beams]
        if not members:
            return None
        staff = min(members, key=lambda event: abs(event.x - digit.center_x)).staff
        beamed = [event for event in members if event.staff == staff]
        with_rests = [
            event
            for event in events
            if event.staff == staff
            and beamed[0].x <= event.x <= beamed[-1].x
            and (near & event.beams or not event.heads)
        ]
        return self._tuplet_run(digit, count, beamed) or self._tuplet_run(digit, count, with_rests)

    def _tuplet_run(
        self,
        digit: Box,
        count: int,
        members: Sequence[Event],
    ) -> list[Event] | None:
        even: list[tuple[float, list[Event]]] = []
        uneven: list[tuple[float, list[Event]]] = []
        for first in range(len(members)):
            for last in range(first + 1, len(members)):
                run = list(members[first : last + 1])
                unit = sum((event.duration for event in run), Fraction(0)) / count
                middle = (run[0].stem_x + run[-1].stem_x) / 2
                distance = abs(middle - digit.center_x)
                is_whole = unit.numerator == 1 and unit.denominator in BEAMED_UNITS
                if is_whole and distance < 1.3 * self._space:
                    has_unit = any(event.duration == unit for event in run)
                    (even if has_unit else uneven).append((distance, run))
        choices = even or uneven
        if not choices:
            return None
        closest = min(distance for distance, _ in choices)
        best = [run for distance, run in choices if distance < closest + 0.3 * self._space]
        return min(best, key=len)

    def _beam_under_digit(self, digit: Box, beams: Sequence[Shape]) -> int | None:
        choices: list[tuple[float, int]] = []
        for index, beam in enumerate(beams):
            distance = max(beam.box.y0 - digit.y1, digit.y0 - beam.box.y1)
            is_centered = abs(beam.box.center_x - digit.center_x) < 1.2 * self._space
            if is_centered and distance < 2 * self._space:
                choices.append((distance, index))
        return min(choices)[1] if choices else None

    def _tuplet_bracket(self, digit: Box) -> tuple[float, float] | None:
        near = [
            line
            for line in self._sloped_lines()
            if min(abs(line.y0 - digit.center_y), abs(line.y1 - digit.center_y)) < 0.8 * self._space
        ]
        left = [line for line in near if 0 <= digit.x0 - line.x1 < 1.2 * self._space]
        right = [line for line in near if 0 <= line.x0 - digit.x1 < 1.2 * self._space]
        if not left or not right:
            return None
        return min(line.x0 for line in left), max(line.x1 for line in right)

    def _sloped_lines(self) -> list[Box]:
        lines = [
            line
            for line in self._page.lines.horizontal
            if line.width < 0.5 * (self._page.system.staves[0].x1 - self._page.system.staves[0].x0)
        ]
        lines.extend(
            segment.box
            for segment in self._page.segments
            if 0.1 * self._space < segment.box.height < 0.5 * segment.box.width
            and segment.box.width >= 0.8 * self._space
        )
        for shape in self._page.shapes:
            box = shape.box
            if shape.is_curved or self._page.is_used(shape) or box.width < 0.8 * self._space:
                continue
            if polygon_area(shape.contours[0]) / box.width < 0.2 * self._space:
                lines.append(box)
        return lines

    def _staff_of_span(
        self,
        span: tuple[float, float],
        digit: Box,
        stems: Sequence[Stem],
    ) -> int:
        inside = [stem for stem in stems if span[0] - self._space <= stem.x <= span[1] + self._space]
        if not inside:
            return self._page.nearest_staff(digit.center_y)
        nearest = min(
            inside,
            key=lambda stem: min(
                abs(stem.line.y0 - digit.center_y),
                abs(stem.line.y1 - digit.center_y),
            ),
        )
        return nearest.heads[0].staff
