#stellovate

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from roblox_piano.recognition.geometry import Box, merge_boxes
from roblox_piano.recognition.glyph_classifier import (
    classify_character,
    classify_music_glyph,
    classify_thin_character,
)
from roblox_piano.recognition.notation import Mark, MarkKind
from roblox_piano.recognition.page_shapes import Shape

DIGITS = tuple("0123456789")
WORD_GAP = 1.6
SLOW_DOWN = re.compile(r"^(poco|a|molto|un|sempre)*(rit|rall|slower|allarg|calando)", re.I)
SPEED_UP = re.compile(r"^(poco|a|molto|un|sempre)*(accel|string(endo)?$)", re.I)
FIRST_TEMPO = re.compile(r"^t?empo(i|l|1|primo)$", re.I)
RESTORE = re.compile(r"^(t?empo|.*at?empo)$|^atempo", re.I)
LOUDER = re.compile(r"^(poco|a|molto|sempre)*cresc", re.I)
SOFTER = re.compile(r"^(poco|a|molto|sempre)*(dim(in|$)|decresc|smorz|morendo)", re.I)
SWING = re.compile(r"^(medium|med|slow|fast|light|easy|jazz)?swing(feel)?$", re.I)
STRAIGHT = re.compile(r"^straight(eighths|8ths|feel)?$", re.I)
SOFT_PEDAL_DOWN = re.compile(r"^(unacorda|uc|consordino)$", re.I)
SOFT_PEDAL_UP = re.compile(r"^(trecorde|tuttelecorde|tc|senzasordino)$", re.I)
WORD_MARKS = (
    (SLOW_DOWN, MarkKind.SLOW_DOWN),
    (SPEED_UP, MarkKind.SPEED_UP),
    (FIRST_TEMPO, MarkKind.FIRST_TEMPO),
    (RESTORE, MarkKind.RESTORE),
    (LOUDER, MarkKind.LOUDER_TEXT),
    (SOFTER, MarkKind.SOFTER_TEXT),
    (SWING, MarkKind.SWING),
    (STRAIGHT, MarkKind.STRAIGHT),
    (SOFT_PEDAL_DOWN, MarkKind.SOFT_PEDAL_DOWN),
    (SOFT_PEDAL_UP, MarkKind.SOFT_PEDAL_UP),
)
NAMED_TEMPOS = {
    "larghetto": 63.0,
    "largo": 50.0,
    "lento": 54.0,
    "adagio": 70.0,
    "andantino": 94.0,
    "andante": 86.0,
    "moderato": 110.0,
    "allegretto": 116.0,
    "allegro": 132.0,
    "vivace": 160.0,
    "presto": 180.0,
}


@dataclass(frozen=True)
class MetronomeMark:
    mark: Mark
    region: Box


@dataclass(frozen=True)
class TextLine:
    text: str
    box: Box


def find_metronome_marks(shapes: Sequence[Shape], space: float) -> list[MetronomeMark]:
    marks: list[MetronomeMark] = []
    for equals in _equals_signs(shapes, space):
        digits, end_x = _number_after(equals, shapes, space)
        unit = _beat_unit_before(equals, shapes, space)
        if unit is None or not digits:
            continue
        unit_length, start_x = unit
        bpm = float(digits) * unit_length
        if 10 <= bpm <= 500:
            marks.append(
                MetronomeMark(
                    Mark(start_x, MarkKind.TEMPO, bpm),
                    Box(
                        start_x - 0.5 * space,
                        equals.center_y - 3.5 * space,
                        end_x + 0.5 * space,
                        equals.center_y + 1.5 * space,
                    ),
                )
            )
    return marks


def read_text_lines(shapes: Iterable[Shape], space: float) -> list[TextLine]:
    lines: list[list[Shape]] = []
    readable = [
        shape
        for shape in shapes
        if 0.35 * space <= shape.box.height <= 4 * space and shape.box.width <= 4 * space
    ]
    for shape in sorted(readable, key=lambda item: item.box.x0):
        host = next(
            (
                line
                for line in lines
                if shape.box.x0 - line[-1].box.x1 < WORD_GAP * space
                and _shares_row(line[-1].box, shape.box, space)
            ),
            None,
        )
        if host is None:
            lines.append([shape])
        else:
            host.append(shape)
    return [
        TextLine(
            "".join(classify_character(shape) or "?" for shape in line),
            merge_boxes([shape.box for shape in line]),
        )
        for line in lines
    ]


def interpret_text(line: TextLine) -> Mark | None:
    compact = re.sub(r"[^A-Za-z0-9]", "", line.text)
    for pattern, kind in WORD_MARKS:
        if pattern.search(compact):
            return Mark(line.box.x0, kind)
    for name, bpm in NAMED_TEMPOS.items():
        if compact.lower().startswith(name):
            return Mark(line.box.x0, MarkKind.TEMPO, bpm, is_estimated=True)
    return None


def _shares_row(first: Box, second: Box, space: float) -> bool:
    overlap = min(first.y1, second.y1) - max(first.y0, second.y0)
    return overlap > 0.3 * min(first.height, second.height) and abs(first.y1 - second.y1) < space


def _equals_signs(shapes: Sequence[Shape], space: float) -> list[Box]:
    signs = [shape.box for shape in shapes if shape.character == "="]
    bars = [
        shape.box
        for shape in shapes
        if shape.character is None
        and 0.5 * space <= shape.box.width <= 2.2 * space
        and shape.box.height <= 0.35 * space
    ]
    for upper in bars:
        for lower in bars:
            gap = lower.center_y - upper.center_y
            is_aligned = abs(upper.x0 - lower.x0) + abs(upper.x1 - lower.x1) < 0.1 * space
            if is_aligned and 0.25 * space < gap < 0.9 * space:
                signs.append(merge_boxes([upper, lower]))
    return signs


def _number_after(equals: Box, shapes: Sequence[Shape], space: float) -> tuple[str, float]:
    row = sorted(
        (
            shape
            for shape in shapes
            if shape.box.x0 >= equals.x1
            and abs(shape.box.center_y - equals.center_y) < 1.2 * space
            and 0.8 * space <= shape.box.height <= 3 * space
        ),
        key=lambda shape: shape.box.x0,
    )
    digits = ""
    end_x = equals.x1
    for shape in row:
        if shape.box.x0 - end_x > (1.8 if not digits else 0.7) * space:
            break
        digit = classify_character(shape, DIGITS) or classify_thin_character(shape)
        if digit is None or digit not in DIGITS:
            break
        digits += digit
        end_x = shape.box.x1
    return digits, end_x


def _beat_unit_before(
    equals: Box,
    shapes: Sequence[Shape],
    space: float,
) -> tuple[float, float] | None:
    names: list[tuple[str, Shape]] = []
    for shape in shapes:
        is_near = equals.x0 - 5 * space < shape.box.x0 and shape.box.x1 <= equals.x0 + 0.1 * space
        if not is_near or abs(shape.box.center_y - equals.center_y) > 3 * space:
            continue
        match = classify_music_glyph(shape, space)
        if match is not None:
            names.append((match.name, shape))
    notes = [item for item in names if item[0].startswith(("note", "metNote"))]
    if not notes:
        return None
    name, note = max(notes, key=lambda item: item[1].box.x0)
    is_sixteenth = "16th" in name or any(other.startswith("flag16th") for other, _ in names)
    has_flag = "8th" in name or any(other.startswith("flag8th") for other, _ in names)
    has_dot = any(
        other == "augmentationDot"
        and shape.box.x0 > note.box.center_x
        and note.box.y0 < shape.box.center_y < note.box.y1
        for other, shape in names
    )
    if "Whole" in name:
        length = 4.0
    elif "Half" in name:
        length = 2.0
    else:
        length = 0.25 if is_sixteenth else 0.5 if has_flag else 1.0
    return length * (1.5 if has_dot else 1.0), note.box.x0
