#stellovate

from __future__ import annotations

from collections.abc import Sequence

from roblox_piano.recognition.expression_area import ExpressionArea, Line
from roblox_piano.recognition.geometry import Box, merge_boxes
from roblox_piano.recognition.loudness import QUIETEST, dynamic_marks
from roblox_piano.recognition.notation import MarkKind
from roblox_piano.recognition.page_shapes import Shape

DYNAMIC_SCALES = (0.65, 1.3)
TIP_SIZES = (0.3, 1.0)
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
    "dynamicFFFF": "ffff",
    "dynamicFFFFF": "fffff",
    "dynamicFFFFFF": "ffffff",
    "dynamicPPPP": "pppp",
    "dynamicPPPPP": "ppppp",
    "dynamicPPPPPP": "pppppp",
    "dynamicNiente": "n",
}


class DynamicsFinder:
    def __init__(self, area: ExpressionArea) -> None:
        self._area = area
        self._space = area.space

    def find_dynamics(self) -> None:
        low, high = DYNAMIC_SCALES
        letters = sorted(
            (
                (DYNAMIC_LETTERS[sign.name], sign.shape)
                for sign in self._area.named_shapes()
                if sign.name in DYNAMIC_LETTERS and low <= sign.scale <= high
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
            if dynamic_marks(text) and not self._is_inside_text(box, shapes):
                self._area.use(shapes)
                found.append((text, box))
        boxes = [box for _, box in found]
        for text, box in found:
            staff = self._marked_staff(box, boxes)
            x = self._area.x_at_event(self._area.nearest_event(box.center_x, self._area.note_events))
            for kind, loudness in dynamic_marks(text):
                self._area.add_mark(x, kind, staff, loudness)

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
            end_x = self._area.x_after(box.x1)
            self._area.add_mark(end_x, MarkKind.LOUDNESS_CHANGE_END, staff)
            if self._has_silent_tip(box, is_louder):
                tip_x = box.x0 if is_louder else end_x
                self._area.add_mark(tip_x, MarkKind.DYNAMIC, staff, QUIETEST)

    def _has_silent_tip(self, hairpin: Box, is_louder: bool) -> bool:
        """A small circle at the closed end means that the sound starts or ends in silence."""
        tip_x = hairpin.x0 if is_louder else hairpin.x1
        circles = [*self._area.rings, *(shape.box for shape in self._area.shapes if shape.is_curved)]
        return any(
            TIP_SIZES[0] * self._space < circle.height < TIP_SIZES[1] * self._space
            and abs(circle.width - circle.height) < 0.15 * self._space
            and abs(circle.center_x - tip_x) < 0.6 * self._space
            and abs(circle.center_y - hairpin.center_y) < 0.3 * self._space
            for circle in circles
        )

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
