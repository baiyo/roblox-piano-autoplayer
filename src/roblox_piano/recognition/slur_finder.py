#stellovate

from __future__ import annotations

from collections.abc import Sequence

from roblox_piano.recognition.expression_area import ExpressionArea, is_letter
from roblox_piano.recognition.geometry import Point, polygon_area
from roblox_piano.recognition.notation import Event
from roblox_piano.recognition.page_shapes import Shape

MINIMUM_SLUR_BEND = 0.15


class SlurFinder:
    def __init__(self, area: ExpressionArea) -> None:
        self._area = area
        self._space = area.space

    def find(self) -> None:
        first_x = min(event.x for event in self._area.note_events)
        for shape in self._area.shapes:
            if self._area.is_used(shape) or not self._is_slur_shape(shape):
                continue
            left = min(shape.contours[0])
            right = max(shape.contours[0])
            staff = min(
                range(len(self._area.staves)),
                key=lambda index: self._slur_distance(index, left, right),
            )
            if self._slur_distance(staff, left, right) == float("inf"):
                continue
            on_staff = [event for event in self._area.note_events if event.staff == staff]
            events = [event for event in on_staff if not event.is_grace]
            enters = left[0] < first_x - 0.3 * self._space
            if not events or (not enters and self._area.nearest_event(left[0], on_staff).is_grace):
                continue
            leaves = right[0] > self._area.notation.x1 - self._space
            start = None if enters else self._area.nearest_event(left[0], events)
            end = None if leaves else self._area.nearest_event(right[0], events)
            if start is not None and end is not None and self._is_tie(start, end, events):
                continue
            if start is not None and leaves and self._is_last_of_voice(start, events):
                continue
            start_x = start.x if start is not None else float("-inf")
            end_x = end.x if end is not None else float("inf")
            for event in events:
                if start_x - 0.1 * self._space <= event.x < end_x - 0.5 * self._space:
                    for head in event.heads:
                        head.is_slurred = True

    def _is_slur_shape(self, shape: Shape) -> bool:
        box = shape.box
        if not shape.is_curved or is_letter(shape) or len(shape.contours) != 1:
            return False
        if box.width < 2 * self._space or box.height > box.width:
            return False
        thickness = polygon_area(shape.contours[0]) / box.width / self._space
        return 0.02 < thickness < 0.35 and self._is_bowed(shape.contours[0])

    def _is_bowed(self, outline: Sequence[Point]) -> bool:
        left, right = min(outline), max(outline)
        slope = (right[1] - left[1]) / (right[0] - left[0])
        bends = [
            y - left[1] - slope * (x - left[0])
            for x, y in outline
            if 0.3 < (x - left[0]) / (right[0] - left[0]) < 0.7
        ]
        least = MINIMUM_SLUR_BEND * self._space
        return bool(bends) and (min(bends) > least or max(bends) < -least)

    def _slur_distance(self, staff: int, left: Point, right: Point) -> float:
        distances: list[float] = []
        for point in (left, right):
            near = [
                self._reach_to(event, point[1])
                for event in self._area.note_events
                if event.staff == staff
                and abs(self._area.event_center(event) - point[0]) < 2 * self._space
            ]
            if near:
                distances.append(min(near))
        if not distances or max(distances) > 5 * self._space:
            return float("inf")
        return sum(distances) / len(distances)

    def _reach_to(self, event: Event, y: float) -> float:
        return min(abs(head.box.center_y - y) for head in event.heads)

    def _is_tie(self, start: Event, end: Event, events: Sequence[Event]) -> bool:
        if start is end:
            return True
        shares_note = bool(
            {head.position for head in start.heads} & {head.position for head in end.heads}
        )
        return shares_note and not any(
            start.x < event.x < end.x and event.stem in (start.stem, end.stem) for event in events
        )

    def _is_last_of_voice(self, start: Event, events: Sequence[Event]) -> bool:
        return not any(event.x > start.x and event.stem is start.stem for event in events)
