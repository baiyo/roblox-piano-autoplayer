#stellovate

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from roblox_piano.recognition.geometry import Box, Point, polygon_area
from roblox_piano.recognition.glyph_classifier import classify_music_glyph
from roblox_piano.recognition.notation import Event, Mark, MarkKind, SystemNotation
from roblox_piano.recognition.page_shapes import Segment, Shape
from roblox_piano.recognition.staves import System

GLYPH_CONFIDENCE = 0.72
MUSIC_FONT_CONFIDENCE = 0.65
PRIVATE_USE = range(0xE000, 0xF900)
MARK_REACH = 2.0


@dataclass(frozen=True)
class Line:
    left: Point
    right: Point

    @property
    def width(self) -> float:
        return self.right[0] - self.left[0]

    @property
    def rise(self) -> float:
        return self.left[1] - self.right[1]


@dataclass(frozen=True)
class NamedShape:
    name: str
    confidence: float
    scale: float
    shape: Shape


def is_letter(shape: Shape) -> bool:
    return shape.character is not None and shape.character.strip().isascii()


def _is_from_music_font(shape: Shape) -> bool:
    """Music fonts keep their signs outside the letters, so such a shape is never a letter."""
    return shape.character is not None and any(ord(item) in PRIVATE_USE for item in shape.character)


class ExpressionArea:
    def __init__(
        self,
        shapes: Sequence[Shape],
        segments: Sequence[Segment],
        system: System,
        notation: SystemNotation,
        rings: Sequence[Box] = (),
    ) -> None:
        self.space = system.space
        self.staves = system.staves
        self.notation = notation
        self.note_events = [event for event in notation.events if event.heads]
        self.shapes = list(shapes)
        self.rings = rings
        self.lines = self._collect_lines(segments)
        self.hooks = [segment.box for segment in segments if self._is_upright(segment.box)]
        self._used: dict[int, Shape] = {}
        self._named = self._name_shapes()

    @property
    def used_shapes(self) -> list[Shape]:
        return list(self._used.values())

    def is_used(self, shape: Shape) -> bool:
        return id(shape) in self._used

    def use(self, shapes: Sequence[Shape]) -> None:
        self._used.update((id(shape), shape) for shape in shapes)

    def named_shapes(self) -> list[NamedShape]:
        """The signs that no finder has claimed yet."""
        return [named for named in self._named if not self.is_used(named.shape)]

    def _name_shapes(self) -> list[NamedShape]:
        named: list[NamedShape] = []
        for shape in self.shapes:
            match = classify_music_glyph(shape, self.space, "expression")
            needed = MUSIC_FONT_CONFIDENCE if _is_from_music_font(shape) else GLYPH_CONFIDENCE
            if match is not None and match.confidence >= needed:
                named.append(NamedShape(match.name, match.confidence, match.scale, shape))
        return named

    def add_mark(
        self,
        x: float,
        kind: MarkKind,
        staff: int | None = None,
        loudness: int | None = None,
    ) -> None:
        self.notation.marks.append(Mark(x, kind, None, staff, loudness))

    def x_at_event(self, event: Event) -> float:
        return self._x_before_barline(event.x + (MARK_REACH - 0.05) * self.space, event.x)

    def x_after(self, x: float) -> float:
        return self._x_before_barline(x + (MARK_REACH - 0.1) * self.space, float("inf"))

    def event_center(self, event: Event) -> float:
        if not event.heads:
            return event.x
        return sum(head.box.center_x for head in event.heads) / len(event.heads)

    def nearest_event(self, x: float, events: Sequence[Event]) -> Event:
        return min(events, key=lambda event: abs(self.event_center(event) - x))

    def event_at(
        self,
        box: Box,
        reach: float,
        offset_limit: float = 1.1,
        only_above: bool = False,
    ) -> Event | None:
        """The note or chord that a sign above or below it belongs to."""
        choices: list[tuple[float, Event]] = []
        for event in self.note_events:
            if event.is_grace or (only_above and event.heads[0].box.center_y > box.center_y):
                continue
            offset = min(abs(head.box.center_x - box.center_x) for head in event.heads)
            distance = max(
                min(head.box.y0 for head in event.heads) - box.center_y,
                box.center_y - max(head.box.y1 for head in event.heads),
            )
            if offset < offset_limit * self.space and 0 < distance < reach * self.space:
                choices.append((distance + offset, event))
        return min(choices, key=lambda choice: choice[0])[1] if choices else None

    def staff_distance(self, staff: int, y: float) -> float:
        area = self.staves[staff]
        return max(area.top - y, y - area.bottom, 0.0)

    def _x_before_barline(self, x: float, start: float) -> float:
        barlines = [barline.x for barline in self.notation.barlines]
        following = [barline for barline in barlines if barline > start + 0.1 * self.space]
        limit = min(following) if following else max(barlines, default=x + 1)
        return min(x, limit - 0.01)

    def _is_upright(self, box: Box) -> bool:
        return box.width < 0.1 * self.space and box.height > 0.3 * self.space

    def _collect_lines(self, segments: Sequence[Segment]) -> list[Line]:
        lines = [
            Line(min(segment.start, segment.end), max(segment.start, segment.end))
            for segment in segments
            if segment.box.width > 0.2 * self.space
        ]
        for shape in self.shapes:
            box = shape.box
            if shape.is_curved or box.width < 2 * self.space or len(shape.contours) != 1:
                continue
            outline = shape.contours[0]
            if polygon_area(outline) / box.width > 0.2 * self.space:
                continue
            left = [y for x, y in outline if x < box.x0 + 0.1 * self.space]
            right = [y for x, y in outline if x > box.x1 - 0.1 * self.space]
            lines.append(
                Line((box.x0, sum(left) / len(left)), (box.x1, sum(right) / len(right)))
            )
        return lines
