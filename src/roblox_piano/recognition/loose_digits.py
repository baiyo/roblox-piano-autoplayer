#stellovate

from __future__ import annotations

from collections.abc import Sequence

from roblox_piano.recognition.geometry import Box, merge_boxes
from roblox_piano.recognition.glyph_classifier import (
    classify_character,
    classify_music_glyph,
    classify_thin_character,
)
from roblox_piano.recognition.system_shapes import DIGIT_NAME, SystemShapes

DIGIT_GAP = 0.5
DIGIT_OVERLAP = 0.4


def read_loose_digits(page: SystemShapes) -> list[tuple[Box, int]]:
    digits: list[tuple[Box, int]] = []
    for shape in page.shapes:
        height = shape.box.height / page.space
        if page.is_used(shape) or not 0.7 <= height <= 2.6:
            continue
        if shape.character is not None and shape.character.isascii() and shape.character.isalpha():
            continue
        if shape.character is not None and shape.character.isdigit():
            digits.append((shape.box, int(shape.character)))
            continue
        match = classify_music_glyph(shape, page.space)
        name = DIGIT_NAME.match(match.name) if match is not None else None
        if name is not None:
            digits.append((shape.box, int(name.group(1))))
            continue
        character = classify_character(shape) or classify_thin_character(shape)
        if character is not None and character.isdigit():
            digits.append((shape.box, int(character)))
    return digits


def join_digits(digits: Sequence[tuple[Box, int]], space: float) -> list[tuple[Box, int]]:
    """Digits of one size that stand side by side are one number."""
    numbers: list[tuple[Box, int]] = []
    for box, digit in sorted(digits, key=lambda item: item[0].x0):
        host = next(
            (index for index, (last, _) in enumerate(numbers) if _is_next_digit(last, box, space)),
            None,
        )
        if host is None:
            numbers.append((box, digit))
        else:
            last, number = numbers[host]
            numbers[host] = (merge_boxes([last, box]), 10 * number + digit)
    return numbers


def _is_next_digit(last: Box, box: Box, space: float) -> bool:
    return (
        -DIGIT_OVERLAP * space < box.x0 - last.x1 < DIGIT_GAP * space
        and box.center_x > last.center_x
        and abs(box.center_y - last.center_y) < 0.3 * space
        and abs(box.height - last.height) < 0.3 * space
    )
