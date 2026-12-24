#stellovate

from __future__ import annotations

from collections.abc import Sequence

from roblox_piano.recognition.expression_area import ExpressionArea, is_letter
from roblox_piano.recognition.geometry import Box, polygon_area
from roblox_piano.recognition.notation import Event, MarkKind


class ArticulationFinder:
    def __init__(self, area: ExpressionArea) -> None:
        self._area = area
        self._space = area.space

    def find_fermatas(self) -> list[Box]:
        areas = [
            shape.box for name, _, shape in self._area.named_shapes() if name.startswith("fermata")
        ]
        for box in areas:
            event = self._area.nearest_event(box.center_x, self._area.notation.events)
            if abs(self._area.event_center(event) - box.center_x) < 1.5 * self._space:
                self._area.add_mark(self._area.x_at_event(event), MarkKind.HOLD)
        return areas

    def find_articulations(self, fermatas: Sequence[Box]) -> None:
        for name, _, shape in self._area.named_shapes():
            box = shape.box
            if any(area.contains(box, self._space) for area in fermatas):
                self._area.use([shape])
            elif name.startswith("artic"):
                owner = self._event_at(box, 7.0)
                if owner is not None:
                    self._area.use([shape])
                    for head in owner.heads:
                        head.is_accented = True
            elif name == "ornamentTrill":
                owner = self._event_at(box, 7.0)
                if owner is not None:
                    self._area.use([shape])
                    max(owner.heads, key=lambda head: head.position).has_trill = True

    def find_staccato_dots(self, fermatas: Sequence[Box]) -> None:
        for shape in self._area.shapes:
            box = shape.box
            is_dot = (
                shape.is_curved
                and not is_letter(shape)
                and 0.25 * self._space < box.width < 0.65 * self._space
                and abs(box.width - box.height) < 0.1 * self._space
                and polygon_area(shape.contours[0]) > 0.7 * box.width * box.height
            )
            if not is_dot or any(area.contains(box, self._space) for area in fermatas):
                continue
            owner = self._dotted_event(box)
            if owner is not None:
                self._area.use([shape])
                for head in owner.heads:
                    head.is_staccato = True

    def _event_at(self, box: Box, reach: float) -> Event | None:
        choices: list[tuple[float, Event]] = []
        for event in self._area.note_events:
            if event.is_grace:
                continue
            offset = min(abs(head.box.center_x - box.center_x) for head in event.heads)
            distance = max(
                min(head.box.y0 for head in event.heads) - box.center_y,
                box.center_y - max(head.box.y1 for head in event.heads),
            )
            if offset < 1.1 * self._space and 0 < distance < reach * self._space:
                choices.append((distance + offset, event))
        return min(choices, key=lambda choice: choice[0])[1] if choices else None

    def _lengthens_a_note(self, dot: Box) -> bool:
        return any(
            0 < dot.x0 - head.box.x1 < 1.2 * self._space
            and abs(dot.center_y - head.box.center_y) < 0.6 * self._space
            for event in self._area.note_events
            for head in event.heads
        )

    def _dotted_event(self, dot: Box) -> Event | None:
        if self._lengthens_a_note(dot):
            return None
        for event in self._area.note_events:
            offset = min(abs(head.box.center_x - dot.center_x) for head in event.heads)
            above = min(head.box.center_y for head in event.heads) - dot.center_y
            below = dot.center_y - max(head.box.center_y for head in event.heads)
            if offset < 0.35 * self._space and 0.7 * self._space < max(above, below) < 2.3 * self._space:
                return event
        return None
