#stellovate

from __future__ import annotations

from roblox_piano.recognition.geometry import Box
from roblox_piano.recognition.glyph_classifier import (
    classify_character,
    classify_music_glyph,
    classify_thin_character,
)
from roblox_piano.recognition.system_shapes import DIGIT_NAME, SystemShapes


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
