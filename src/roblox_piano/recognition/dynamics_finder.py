#stellovate

from __future__ import annotations

from collections.abc import Sequence

from roblox_piano.recognition.expression_area import ExpressionArea, Line
from roblox_piano.recognition.geometry import Box, merge_boxes
from roblox_piano.recognition.notation import MarkKind
from roblox_piano.recognition.page_shapes import Shape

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


class DynamicsFinder:
    def __init__(self, area: ExpressionArea) -> None:
        self._area = area
        self._space = area.space

    def find_dynamics(self) -> None:
        low, high = DYNAMIC_SCALES
        letters = sorted(
            (
                (DYNAMIC_LETTERS[name], shape)
                for name, scale, shape in self._area.named_shapes()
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
                self._area.use(shapes)
                found.append((text, box))
        boxes = [box for _, box in found]
        for text, box in found:
            staff = self._marked_staff(box, boxes)
            x = self._area.x_at_event(self._area.nearest_event(box.center_x, self._area.note_events))
            if text in DYNAMIC_LOUDNESS:
                self._area.add_mark(x, MarkKind.DYNAMIC, staff, DYNAMIC_LOUDNESS[text])
                continue
            self._area.add_mark(x, MarkKind.STRONG_ACCENT, staff, STRONG_ACCENTS[text])
            if text in SOFT_AFTER_ACCENT:
                self._area.add_mark(x, MarkKind.DYNAMIC, staff, DYNAMIC_LOUDNESS["p"])

    def find_hairpins(self) -> None:
        candidates = sorted(
            (line for line in self._area.lines if line.width >= 1.5 * self._space),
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
            self._area.add_mark(box.x0, kind, staff)
            self._area.add_mark(self._area.x_after(box.x1), MarkKind.LOUDNESS_CHANGE_END, staff)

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
            for shape in self._area.shapes
        )

    def _marked_staff(self, box: Box, others: Sequence[Box]) -> int | None:
        if len(self._area.staves) == 1:
            return None
        nearest = min(
            range(len(self._area.staves)),
            key=lambda staff: self._area.staff_distance(staff, box.center_y),
        )
        for other in others:
            is_beside = other.x0 < box.x1 + 2 * self._space and other.x1 > box.x0 - 2 * self._space
            if other is not box and is_beside and abs(other.center_y - box.center_y) > 3 * self._space:
                return 0 if box.center_y < other.center_y else nearest
        return None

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
