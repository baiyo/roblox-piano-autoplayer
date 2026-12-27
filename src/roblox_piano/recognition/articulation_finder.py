#stellovate

from __future__ import annotations

from collections.abc import Sequence

from roblox_piano.recognition.expression_area import (
    ExpressionArea,
    NamedShape,
    is_letter,
)
from roblox_piano.recognition.geometry import Box, polygon_area
from roblox_piano.recognition.notation import Event

SIGN_REACH = 7.0
CLOSE_SIGN_REACH = 3.0
CENTERED = 0.45
REST_DOT_REACH = 2.5
DOTTED_NUMERATORS = (3, 7)
WEDGE_CONFIDENCE = 0.8


class ArticulationFinder:
    """Find the signs at a note that change how loud it is or how long it is held."""

    def __init__(self, area: ExpressionArea, fermatas: Sequence[Box]) -> None:
        self._area = area
        self._space = area.space
        self._fermatas = fermatas
        self._signs: list[tuple[Box, Event]] = []

    def find(self) -> None:
        for sign in self._area.named_shapes():
            owner = self._owner_of_sign(sign)
            if owner is None:
                continue
            name, shape = sign.name, sign.shape
            self._area.use([shape])
            self._signs.append((shape.box, owner))
            for head in owner.heads:
                head.is_accented |= name == "articAccent"
                head.is_marcato |= name.startswith("articMarcato")
                head.is_staccatissimo |= name.startswith("articStaccatissimo")
        self._find_tenuto_lines()
        self._find_staccato_dots()

    def _owner_of_sign(self, sign: NamedShape) -> Event | None:
        if sign.name.startswith(("articAccent", "articMarcato")):
            only_above = sign.name == "articMarcatoBelow"
            return self._area.event_at(sign.shape.box, SIGN_REACH, only_above=only_above)
        is_wedge = sign.name.startswith("articStaccatissimo") and sign.confidence >= WEDGE_CONFIDENCE
        if is_wedge and not is_letter(sign.shape):
            return self._area.event_at(sign.shape.box, CLOSE_SIGN_REACH, CENTERED)
        return None

    def _find_tenuto_lines(self) -> None:
        for shape in self._area.shapes:
            box = shape.box
            is_short_line = (
                0.9 * self._space < box.width < 2 * self._space
                and 0.08 * self._space < box.height < 0.3 * self._space
                and polygon_area(shape.contours[0]) > 0.75 * box.width * box.height
            )
            if not is_short_line or self._area.is_used(shape):
                continue
            owner = self._area.event_at(box, CLOSE_SIGN_REACH, CENTERED)
            if owner is None or self._is_ledger_line(box, owner):
                continue
            self._area.use([shape])
            self._signs.append((box, owner))
            for head in owner.heads:
                head.is_tenuto = True

    def _is_ledger_line(self, line: Box, owner: Event) -> bool:
        """A note far from the staff has short lines between it and the staff."""
        staff = self._area.staves[owner.staff]
        head_y = owner.heads[0].box.center_y
        is_beyond_staff = line.center_y < staff.top or line.center_y > staff.bottom
        is_towards_staff = (line.center_y > head_y) == (head_y < staff.top)
        lines_down = (line.center_y - staff.top) / staff.space
        return is_beyond_staff and is_towards_staff and abs(lines_down - round(lines_down)) < 0.15

    def _find_staccato_dots(self) -> None:
        for shape in self._area.shapes:
            box = shape.box
            is_dot = (
                shape.is_curved
                and not is_letter(shape)
                and 0.25 * self._space < box.width < 0.65 * self._space
                and abs(box.width - box.height) < 0.1 * self._space
                and polygon_area(shape.contours[0]) > 0.7 * box.width * box.height
            )
            if not is_dot or any(area.contains(box, self._space) for area in self._fermatas):
                continue
            owner = self._dotted_event(box) or self._event_of_neighbour(box)
            if owner is not None:
                self._area.use([shape])
                for head in owner.heads:
                    head.is_staccato = True

    def _event_of_neighbour(self, dot: Box) -> Event | None:
        """A dot can stand on the far side of an accent or a line."""
        return next(
            (
                owner
                for box, owner in self._signs
                if abs(box.center_x - dot.center_x) < 0.3 * self._space
                and -0.4 * self._space
                < max(box.y0 - dot.y1, dot.y0 - box.y1)
                < 0.8 * self._space
            ),
            None,
        )

    def _lengthens_a_note(self, dot: Box) -> bool:
        return any(
            0 < dot.x0 - head.box.x1 < 1.2 * self._space
            and abs(dot.center_y - head.box.center_y) < 0.6 * self._space
            for event in self._area.note_events
            for head in event.heads
        )

    def _lengthens_a_rest(self, dot: Box) -> bool:
        return any(
            not event.heads
            and event.duration.numerator in DOTTED_NUMERATORS
            and 0 < dot.x0 - event.x < REST_DOT_REACH * self._space
            and self._area.staff_distance(event.staff, dot.center_y) == 0
            for event in self._area.notation.events
        )

    def _dotted_event(self, dot: Box) -> Event | None:
        if self._lengthens_a_note(dot) or self._lengthens_a_rest(dot):
            return None
        for event in self._area.note_events:
            offset = min(abs(head.box.center_x - dot.center_x) for head in event.heads)
            above = min(head.box.center_y for head in event.heads) - dot.center_y
            below = dot.center_y - max(head.box.center_y for head in event.heads)
            if offset < 0.35 * self._space and 0.7 * self._space < max(above, below) < 2.3 * self._space:
                return event
        return None
