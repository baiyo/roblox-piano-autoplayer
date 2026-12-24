#stellovate

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from roblox_piano.recognition.geometry import Box, Point, merge_boxes, polygon_area
from roblox_piano.recognition.glyph_classifier import classify_music_glyph
from roblox_piano.recognition.notation import Event, Mark, MarkKind, SystemNotation
from roblox_piano.recognition.page_shapes import Segment, Shape
from roblox_piano.recognition.staves import System

MINIMUM_SLUR_BEND = 0.15
GLYPH_CONFIDENCE = 0.72
DYNAMIC_SCALES = (0.65, 1.3)
SHARED_BASELINE = 0.9
LETTER_GAP = 0.6
DYNAMIC_LETTERS = {
    "dynamicPiano": "p",
    "dynamicMezzo": "m",
    "dynamicForte": "f",
    "dynamicRinforzando": "r",
    "dynamicSforzando": "s",
    "dynamicZ": "z",
    "dynamicPPP": "ppp",
    "dynamicPP": "pp",
    "dynamicMP": "mp",
    "dynamicFF": "ff",
    "dynamicFFF": "fff",
}
DYNAMIC_LOUDNESS = {
    "ppp": 16,
    "pp": 33,
    "p": 49,
    "mp": 64,
    "mf": 80,
    "f": 96,
    "ff": 112,
    "fff": 126,
}
STRONG_ACCENTS = {
    "sf": 112,
    "sfz": 112,
    "fz": 112,
    "sffz": 126,
    "rf": 112,
    "rfz": 112,
    "fp": 96,
    "sfp": 112,
}
SOFT_AFTER_ACCENT = frozenset({"fp", "sfp"})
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


def _is_letter(shape: Shape) -> bool:
    return shape.character is not None and shape.character.strip().isascii()


class ExpressionFinder:
    def __init__(
        self,
        shapes: Sequence[Shape],
        segments: Sequence[Segment],
        system: System,
        notation: SystemNotation,
    ) -> None:
        self._space = system.space
        self._staves = system.staves
        self._notation = notation
        self._note_events = [event for event in notation.events if event.heads]
        self._shapes = list(shapes)
        self._lines = self._collect_lines(segments)
        self._hooks = [segment.box for segment in segments if self._is_upright(segment.box)]
        self.used: set[int] = set()

    def find(self) -> None:
        if not self._note_events:
            return
        self._find_dynamics()
        self._find_hairpins()
        fermatas = self._find_fermatas()
        self._find_articulations(fermatas)
        self._find_pedal_signs()
        self._find_pedal_lines()
        self._find_arpeggios()
        self._find_staccato_dots(fermatas)
        self._find_slurs()

    def _use(self, shapes: Sequence[Shape]) -> None:
        self.used.update(id(shape) for shape in shapes)

    def _named_shapes(self) -> list[tuple[str, float, Shape]]:
        named: list[tuple[str, float, Shape]] = []
        for shape in self._shapes:
            match = classify_music_glyph(shape, self._space, "expression")
            if match is not None and match.confidence >= GLYPH_CONFIDENCE:
                named.append((match.name, match.scale, shape))
        return named

    def _is_upright(self, box: Box) -> bool:
        return box.width < 0.1 * self._space and box.height > 0.3 * self._space

    def _collect_lines(self, segments: Sequence[Segment]) -> list[Line]:
        lines = [
            Line(min(segment.start, segment.end), max(segment.start, segment.end))
            for segment in segments
            if segment.box.width > 0.2 * self._space
        ]
        for shape in self._shapes:
            box = shape.box
            if shape.is_curved or box.width < 2 * self._space or len(shape.contours) != 1:
                continue
            outline = shape.contours[0]
            if polygon_area(outline) / box.width > 0.2 * self._space:
                continue
            left = [y for x, y in outline if x < box.x0 + 0.1 * self._space]
            right = [y for x, y in outline if x > box.x1 - 0.1 * self._space]
            lines.append(
                Line((box.x0, sum(left) / len(left)), (box.x1, sum(right) / len(right)))
            )
        return lines

    def _staff_distance(self, staff: int, y: float) -> float:
        area = self._staves[staff]
        return max(area.top - y, y - area.bottom, 0.0)

    def _add_mark(
        self,
        x: float,
        kind: MarkKind,
        staff: int | None = None,
        loudness: int | None = None,
    ) -> None:
        self._notation.marks.append(Mark(x, kind, None, staff, loudness))

    def _x_at_event(self, event: Event) -> float:
        return self._x_before_barline(event.x + (MARK_REACH - 0.05) * self._space, event.x)

    def _x_after(self, x: float) -> float:
        return self._x_before_barline(x + (MARK_REACH - 0.1) * self._space, float("inf"))

    def _x_before_barline(self, x: float, start: float) -> float:
        barlines = [barline.x for barline in self._notation.barlines]
        following = [barline for barline in barlines if barline > start + 0.1 * self._space]
        limit = min(following) if following else max(barlines, default=x + 1)
        return min(x, limit - 0.01)

    def _event_center(self, event: Event) -> float:
        if not event.heads:
            return event.x
        return sum(head.box.center_x for head in event.heads) / len(event.heads)

    def _nearest_event(self, x: float, events: Sequence[Event]) -> Event:
        return min(events, key=lambda event: abs(self._event_center(event) - x))

    def _find_dynamics(self) -> None:
        low, high = DYNAMIC_SCALES
        letters = sorted(
            (
                (DYNAMIC_LETTERS[name], shape)
                for name, scale, shape in self._named_shapes()
                if name in DYNAMIC_LETTERS and low <= scale <= high
            ),
            key=lambda item: item[1].box.x0,
        )
        words: list[list[tuple[str, Shape]]] = []
        for letter, shape in letters:
            host = next((word for word in words if self._continues(word[-1][1], shape)), None)
            if host is None:
                words.append([(letter, shape)])
            else:
                host.append((letter, shape))
        found: list[tuple[str, Box]] = []
        for word in words:
            text = "".join(letter for letter, _ in word)
            shapes = [shape for _, shape in word]
            box = merge_boxes([shape.box for shape in shapes])
            is_known = text in DYNAMIC_LOUDNESS or text in STRONG_ACCENTS
            if is_known and not self._is_inside_text(box, shapes):
                self._use(shapes)
                found.append((text, box))
        boxes = [box for _, box in found]
        for text, box in found:
            staff = self._marked_staff(box, boxes)
            x = self._x_at_event(self._nearest_event(box.center_x, self._note_events))
            if text in DYNAMIC_LOUDNESS:
                self._add_mark(x, MarkKind.DYNAMIC, staff, DYNAMIC_LOUDNESS[text])
                continue
            self._add_mark(x, MarkKind.STRONG_ACCENT, staff, STRONG_ACCENTS[text])
            if text in SOFT_AFTER_ACCENT:
                self._add_mark(x, MarkKind.DYNAMIC, staff, DYNAMIC_LOUDNESS["p"])

    def _continues(self, previous: Shape, shape: Shape) -> bool:
        gap = shape.box.x0 - previous.box.x1
        is_level = (
            min(previous.box.y1, shape.box.y1) - max(previous.box.y0, shape.box.y0)
            > 0.5 * self._space
        )
        return is_level and -1.4 * self._space < gap < LETTER_GAP * self._space

    def _is_inside_text(self, box: Box, own: Sequence[Shape]) -> bool:
        return any(
            0.6 * self._space < shape.box.height < 3 * self._space
            and shape.box.width < 3 * self._space
            and not any(shape is member for member in own)
            and abs(shape.box.y1 - box.y1) < SHARED_BASELINE * self._space
            and -0.2 * self._space
            < max(box.x0 - shape.box.x1, shape.box.x0 - box.x1)
            < LETTER_GAP * self._space
            for shape in self._shapes
        )

    def _marked_staff(self, box: Box, others: Sequence[Box]) -> int | None:
        if len(self._staves) == 1:
            return None
        nearest = min(
            range(len(self._staves)),
            key=lambda staff: self._staff_distance(staff, box.center_y),
        )
        for other in others:
            is_beside = other.x0 < box.x1 + 2 * self._space and other.x1 > box.x0 - 2 * self._space
            if other is not box and is_beside and abs(other.center_y - box.center_y) > 3 * self._space:
                return 0 if box.center_y < other.center_y else nearest
        return None

    def _find_hairpins(self) -> None:
        candidates = sorted(
            (line for line in self._lines if line.width >= 1.5 * self._space),
            key=lambda line: min(line.left[1], line.right[1]),
        )
        found: list[tuple[Box, bool]] = []
        for index, upper in enumerate(candidates):
            for lower in candidates[index + 1 :]:
                opening = self._hairpin_opening(upper, lower)
                if opening is None:
                    continue
                box = Box(
                    upper.left[0],
                    min(upper.left[1], upper.right[1]),
                    upper.right[0],
                    max(lower.left[1], lower.right[1]),
                )
                found.append((box, opening > 0))
        boxes = [box for box, _ in found]
        for box, is_louder in found:
            staff = self._marked_staff(box, boxes)
            kind = MarkKind.LOUDER if is_louder else MarkKind.SOFTER
            self._add_mark(box.x0, kind, staff)
            self._add_mark(self._x_after(box.x1), MarkKind.LOUDNESS_CHANGE_END, staff)

    def _hairpin_opening(self, upper: Line, lower: Line) -> float | None:
        tolerance = 0.3 * self._space
        if (
            abs(upper.left[0] - lower.left[0]) > tolerance
            or abs(upper.right[0] - lower.right[0]) > tolerance
        ):
            return None
        left_gap = lower.left[1] - upper.left[1]
        right_gap = lower.right[1] - upper.right[1]
        opening = right_gap - left_gap
        is_mirrored = upper.rise * lower.rise < 0 and abs(upper.rise + lower.rise) < 0.3 * abs(opening)
        is_sized = min(left_gap, right_gap) > -tolerance and max(left_gap, right_gap) < 4 * self._space
        return opening if is_mirrored and is_sized and abs(opening) > 0.25 * self._space else None

    def _find_fermatas(self) -> list[Box]:
        areas = [
            shape.box for name, _, shape in self._named_shapes() if name.startswith("fermata")
        ]
        for box in areas:
            event = self._nearest_event(box.center_x, self._notation.events)
            if abs(self._event_center(event) - box.center_x) < 1.5 * self._space:
                self._add_mark(self._x_at_event(event), MarkKind.HOLD)
        return areas

    def _find_articulations(self, fermatas: Sequence[Box]) -> None:
        for name, _, shape in self._named_shapes():
            box = shape.box
            if any(area.contains(box, self._space) for area in fermatas):
                self._use([shape])
            elif name.startswith("artic"):
                owner = self._event_at(box, 7.0)
                if owner is not None:
                    self._use([shape])
                    for head in owner.heads:
                        head.is_accented = True
            elif name == "ornamentTrill":
                owner = self._event_at(box, 7.0)
                if owner is not None:
                    self._use([shape])
                    max(owner.heads, key=lambda head: head.position).has_trill = True

    def _event_at(self, box: Box, reach: float) -> Event | None:
        choices: list[tuple[float, Event]] = []
        for event in self._note_events:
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

    def _find_pedal_signs(self) -> None:
        for name, _, shape in self._named_shapes():
            if name not in ("pedalMark", "pedalUp") or shape.box.center_y < self._staves[-1].bottom:
                continue
            self._use([shape])
            if name == "pedalMark":
                self._add_mark(shape.box.x0, MarkKind.PEDAL_DOWN)
            else:
                self._add_mark(self._x_after(shape.box.x0), MarkKind.PEDAL_UP)

    def _find_pedal_lines(self) -> None:
        floor = self._staves[-1].bottom + 1.5 * self._space
        level = [
            line
            for line in self._lines
            if abs(line.rise) < 0.05 * self._space
            and line.width > self._space
            and line.left[1] > floor
        ]
        rows: list[list[Line]] = []
        for line in sorted(level, key=lambda item: item.left):
            row = next(
                (row for row in rows if abs(row[-1].right[1] - line.left[1]) < 0.1 * self._space),
                None,
            )
            if row is None:
                rows.append([line])
            else:
                row.append(line)
        for row in rows:
            self._add_pedal_row(row)

    def _add_pedal_row(self, row: Sequence[Line]) -> None:
        first_x = min(event.x for event in self._notation.events)
        spans: list[list[Line]] = []
        for line in row:
            if spans and self._is_notch(spans[-1][-1], line):
                spans[-1].append(line)
            else:
                spans.append([line])
        for span in spans:
            left, right = span[0].left, span[-1].right
            starts_here = self._has_hook(left)
            ends_here = self._has_hook(right)
            is_carried_in = left[0] < first_x and not starts_here
            is_carried_out = right[0] > self._notation.x1 - 2 * self._space and not ends_here
            if not (starts_here or is_carried_in or len(span) > 1) or not (
                ends_here or is_carried_out or len(span) > 1
            ):
                continue
            self._add_mark(left[0], MarkKind.PEDAL_DOWN)
            for before, after in zip(span, span[1:]):
                notch = (before.right[0] + after.left[0]) / 2
                event = self._nearest_event(notch, self._notation.events)
                self._add_mark(self._x_at_event(event), MarkKind.PEDAL_UP)
                self._add_mark(self._x_at_event(event), MarkKind.PEDAL_DOWN)
            end = MarkKind.PEDAL_CONTINUES if is_carried_out else MarkKind.PEDAL_UP
            self._add_mark(self._x_after(right[0]), end)

    def _is_notch(self, before: Line, after: Line) -> bool:
        if not 0.2 * self._space < after.left[0] - before.right[0] < 2 * self._space:
            return False
        return any(
            abs(line.left[0] - before.right[0]) < 0.1 * self._space
            and abs(line.left[1] - before.right[1]) < 0.1 * self._space
            and line.rise > 0.3 * self._space
            for line in self._lines
        )

    def _has_hook(self, point: Point) -> bool:
        tolerance = 0.2 * self._space
        return any(
            abs(hook.center_x - point[0]) < tolerance and abs(hook.y1 - point[1]) < tolerance
            for hook in self._hooks
        )

    def _find_arpeggios(self) -> None:
        waves = sorted(
            (
                shape
                for shape in self._shapes
                if shape.is_curved
                and id(shape) not in self.used
                and not _is_letter(shape)
                and 0.3 * self._space < shape.box.width < 1.1 * self._space
                and shape.box.height > 0.8 * self._space
            ),
            key=lambda shape: (round(shape.box.x0 / (0.1 * self._space)), shape.box.y0),
        )
        columns: list[list[Shape]] = []
        for shape in waves:
            last = columns[-1][-1] if columns else None
            if (
                last is not None
                and abs(last.box.x0 - shape.box.x0) < 0.15 * self._space
                and abs(last.box.height - shape.box.height) < 0.1 * self._space
                and shape.box.y0 - last.box.y1 < 0.15 * self._space
            ):
                columns[-1].append(shape)
            else:
                columns.append([shape])
        for index, column in enumerate(columns):
            box = merge_boxes([shape.box for shape in column])
            is_wave = len(column) > 1 or self._turn_count(column[0]) > 5
            if not is_wave or box.height < 1.5 * self._space:
                continue
            members = [
                head
                for event in self._note_events
                for head in event.heads
                if -0.2 * self._space < head.box.x0 - box.x1 < 3 * self._space
                and box.y0 - self._space < head.box.center_y < box.y1 + self._space
            ]
            if not members:
                continue
            first_x = min(head.box.x0 for head in members)
            self._use(column)
            for head in members:
                if head.box.x0 < first_x + 1.6 * self._space:
                    head.arpeggio = index

    def _turn_count(self, shape: Shape) -> int:
        xs = [point[0] for point in shape.contours[0]]
        steps = [after - before for before, after in zip(xs, xs[1:]) if after != before]
        return sum(1 for before, after in zip(steps, steps[1:]) if before * after < 0)

    def _find_staccato_dots(self, fermatas: Sequence[Box]) -> None:
        for shape in self._shapes:
            box = shape.box
            is_dot = (
                shape.is_curved
                and not _is_letter(shape)
                and 0.25 * self._space < box.width < 0.65 * self._space
                and abs(box.width - box.height) < 0.1 * self._space
                and polygon_area(shape.contours[0]) > 0.7 * box.width * box.height
            )
            if not is_dot or any(area.contains(box, self._space) for area in fermatas):
                continue
            owner = self._dotted_event(box)
            if owner is not None:
                self._use([shape])
                for head in owner.heads:
                    head.is_staccato = True

    def _lengthens_a_note(self, dot: Box) -> bool:
        return any(
            0 < dot.x0 - head.box.x1 < 1.2 * self._space
            and abs(dot.center_y - head.box.center_y) < 0.6 * self._space
            for event in self._note_events
            for head in event.heads
        )

    def _dotted_event(self, dot: Box) -> Event | None:
        if self._lengthens_a_note(dot):
            return None
        for event in self._note_events:
            offset = min(abs(head.box.center_x - dot.center_x) for head in event.heads)
            above = min(head.box.center_y for head in event.heads) - dot.center_y
            below = dot.center_y - max(head.box.center_y for head in event.heads)
            if offset < 0.35 * self._space and 0.7 * self._space < max(above, below) < 2.3 * self._space:
                return event
        return None

    def _find_slurs(self) -> None:
        first_x = min(event.x for event in self._note_events)
        for shape in self._shapes:
            if id(shape) in self.used or not self._is_slur_shape(shape):
                continue
            left = min(shape.contours[0])
            right = max(shape.contours[0])
            staff = min(
                range(len(self._staves)),
                key=lambda index: self._slur_distance(index, left, right),
            )
            if self._slur_distance(staff, left, right) == float("inf"):
                continue
            on_staff = [event for event in self._note_events if event.staff == staff]
            events = [event for event in on_staff if not event.is_grace]
            enters = left[0] < first_x - 0.3 * self._space
            if not events or (not enters and self._nearest_event(left[0], on_staff).is_grace):
                continue
            leaves = right[0] > self._notation.x1 - self._space
            start = None if enters else self._nearest_event(left[0], events)
            end = None if leaves else self._nearest_event(right[0], events)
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
        if not shape.is_curved or _is_letter(shape) or len(shape.contours) != 1:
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
                for event in self._note_events
                if event.staff == staff
                and abs(self._event_center(event) - point[0]) < 2 * self._space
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
