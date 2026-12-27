#stellovate

from __future__ import annotations

from roblox_piano.recognition.expression_area import ExpressionArea, is_letter
from roblox_piano.recognition.geometry import Box
from roblox_piano.recognition.notation import MarkKind

BREATHS = frozenset({"breathMarkComma", "breathMarkTick"})
BREATH_CONFIDENCE = 0.8
FERMATA_REACH = 1.5
BARLINE_REACH = 0.6


class PauseFinder:
    """Find the signs that stop the music for a moment."""

    def __init__(self, area: ExpressionArea) -> None:
        self._area = area
        self._space = area.space

    def find_fermatas(self) -> list[Box]:
        fermatas = [sign for sign in self._area.named_shapes() if sign.name.startswith("fermata")]
        boxes = [sign.shape.box for sign in fermatas]
        for box in boxes:
            event = self._area.nearest_event(box.center_x, self._area.notation.events)
            event_distance = abs(self._area.event_center(event) - box.center_x)
            barline_x = min(
                (barline.x for barline in self._area.notation.barlines),
                key=lambda x: abs(x - box.center_x),
                default=float("inf"),
            )
            barline_distance = abs(barline_x - box.center_x)
            if barline_distance < BARLINE_REACH * self._space and barline_distance < event_distance:
                self._area.add_mark(barline_x - 0.01, MarkKind.PAUSE)
            elif event_distance < FERMATA_REACH * self._space:
                self._area.add_mark(self._area.x_at_event(event), MarkKind.HOLD)
        for shape in self._area.shapes:
            if any(box.contains(shape.box, self._space) for box in boxes):
                self._area.use([shape])
        return boxes

    def find_breaths(self) -> None:
        """A breath shortens the note before it."""
        for sign in self._area.named_shapes():
            box = sign.shape.box
            is_breath = sign.name in BREATHS and sign.confidence >= BREATH_CONFIDENCE
            staff = self._staff_at_top_line(box)
            if not is_breath or is_letter(sign.shape) or staff is None:
                continue
            before = [
                event
                for event in self._area.note_events
                if event.staff == staff and event.x < box.x0 and not event.is_grace
            ]
            if not before:
                continue
            self._area.use([sign.shape])
            for head in max(before, key=lambda event: event.x).heads:
                head.ends_early = True

    def find_caesuras(self) -> None:
        strokes = [sign.shape for sign in self._area.named_shapes() if sign.name.startswith("caesura")]
        for first in strokes:
            for second in strokes:
                gap = second.box.x0 - first.box.x0
                is_pair = (
                    0 < gap < 1.2 * self._space
                    and abs(first.box.center_y - second.box.center_y) < 0.2 * self._space
                )
                if is_pair and self._staff_at_top_line(first.box) is not None:
                    self._area.use([first, second])
                    self._area.add_mark(second.box.center_x, MarkKind.PAUSE)

    def _staff_at_top_line(self, box: Box) -> int | None:
        return next(
            (
                index
                for index, staff in enumerate(self._area.staves)
                if staff.top - 2.5 * self._space < box.center_y < staff.top + 1.2 * self._space
            ),
            None,
        )
