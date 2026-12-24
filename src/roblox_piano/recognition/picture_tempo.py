#stellovate

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from roblox_piano.recognition.picture_engine import PictureEngine
from roblox_piano.recognition.program_runner import ProgramError

TEXT_SCRIPT = Path(__file__).with_name("picture_text.py")
TEMPO_TEXT = re.compile(r"=\s*(\d{2,3})(?!\s*[\d.,])")
MINIMUM_BPM = 30
MAXIMUM_BPM = 300
MINIMUM_CERTAINTY = 0.85
SPECK_PIXELS = 4


@dataclass(frozen=True)
class InkShape:
    pixels: frozenset[tuple[int, int]]

    @property
    def x0(self) -> int:
        return min(x for x, _ in self.pixels)

    @property
    def x1(self) -> int:
        return max(x for x, _ in self.pixels) + 1

    @property
    def y0(self) -> int:
        return min(y for _, y in self.pixels)

    @property
    def y1(self) -> int:
        return max(y for _, y in self.pixels) + 1

    @property
    def width(self) -> int:
        return self.x1 - self.x0

    @property
    def height(self) -> int:
        return self.y1 - self.y0


def read_picture_tempo(engine: PictureEngine, sheet: Path) -> int | None:
    """Return the quarter note tempo printed above the first bars, if it is certain."""
    try:
        return tempo_from_texts(engine.run_script(TEXT_SCRIPT, [sheet])[-1])
    except (ProgramError, IndexError, KeyError, TypeError, ValueError):
        return None


def tempo_from_texts(document: str) -> int | None:
    renders = json.loads(document)
    tempos = {_tempo_of_render(render) for render in renders}
    return tempos.pop() if len(tempos) == 1 else None


def _tempo_of_render(texts: list[dict[str, object]]) -> int | None:
    marks = [text for text in texts if TEMPO_TEXT.search(str(text["text"]))]
    if len(marks) != 1:
        return None
    match = TEMPO_TEXT.search(str(marks[0]["text"]))
    certainty, ink = marks[0]["certainty"], marks[0]["ink"]
    if match is None or not isinstance(certainty, float) or not isinstance(ink, list):
        return None
    bpm = int(match.group(1))
    is_certain = certainty >= MINIMUM_CERTAINTY and MINIMUM_BPM <= bpm <= MAXIMUM_BPM
    return bpm if is_certain and has_quarter_note(ink) else None


def has_quarter_note(rows: Sequence[str]) -> bool:
    """Tell whether the ink just left of the equals sign is a plain quarter note."""
    shapes = _find_shapes(rows)
    equals = _find_equals_sign(shapes)
    if equals is None:
        return False
    before = [shape for shape in shapes if shape.x1 <= equals.x0 + 1]
    if not before:
        return False
    note = max(before, key=lambda shape: shape.x1)
    return equals.x0 - note.x1 <= 2 * equals.width and _is_quarter_note(note)


def _is_quarter_note(note: InkShape) -> bool:
    if not 1.7 * note.width <= note.height <= 4.5 * note.width:
        return False
    head_top = note.y1 - 0.75 * note.width
    head = InkShape(frozenset(pixel for pixel in note.pixels if pixel[1] >= head_top))
    stem = InkShape(
        frozenset(pixel for pixel in note.pixels if pixel[1] < note.y0 + 0.5 * note.height)
    )
    is_filled = len(head.pixels) >= 0.65 * head.width * head.height
    return is_filled and stem.width <= 0.4 * note.width


def _find_equals_sign(shapes: Sequence[InkShape]) -> InkShape | None:
    bars = [shape for shape in shapes if shape.width >= 2 * shape.height]
    for upper in bars:
        for lower in bars:
            is_stacked = 0 < lower.y0 - upper.y1 < upper.width
            is_aligned = abs(lower.x0 - upper.x0) + abs(lower.x1 - upper.x1) < 0.4 * upper.width
            if is_stacked and is_aligned:
                return InkShape(upper.pixels | lower.pixels)
    return None


def _find_shapes(rows: Sequence[str]) -> list[InkShape]:
    unused = {(x, y) for y, row in enumerate(rows) for x, value in enumerate(row) if value == "#"}
    shapes: list[InkShape] = []
    while unused:
        waiting = [unused.pop()]
        pixels = set(waiting)
        while waiting:
            x, y = waiting.pop()
            around = {(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)} & unused
            unused -= around
            pixels |= around
            waiting.extend(around)
        if len(pixels) > SPECK_PIXELS:
            shapes.append(InkShape(frozenset(pixels)))
    return shapes
