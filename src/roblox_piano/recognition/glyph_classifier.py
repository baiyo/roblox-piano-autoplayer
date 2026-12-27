#stellovate

from __future__ import annotations

import json
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files
from typing import Any

from roblox_piano.recognition.geometry import (
    overlap_ratio,
    rasterize,
    tolerant_overlap_ratio,
)
from roblox_piano.recognition.page_shapes import Shape

ASPECT_PENALTY = 0.6
SCALE_PENALTY = 0.25
SMALLEST_SCALE = 0.45
LARGEST_SCALE = 1.4
MUSIC_THRESHOLD = 0.62
TEXT_THRESHOLD = 0.6
THIN_TEXT_THRESHOLD = 0.85


@dataclass(frozen=True)
class GlyphTemplate:
    name: str
    width: float
    height: float
    top: float
    bits: int


@dataclass(frozen=True)
class GlyphMatch:
    name: str
    confidence: float
    scale: float
    anchor_y: float


@lru_cache(maxsize=1)
def _load_templates() -> dict[str, tuple[GlyphTemplate, ...]]:
    source = files("roblox_piano.recognition").joinpath("data/glyph_templates.json")
    raw: dict[str, list[dict[str, Any]]] = json.loads(source.read_text(encoding="utf-8"))
    return {
        kind: tuple(
            GlyphTemplate(
                entry["name"],
                entry["width"],
                entry["height"],
                entry["top"],
                int(entry["bits"], 16),
            )
            for entry in entries
        )
        for kind, entries in raw.items()
    }


def classify_music_glyph(
    shape: Shape,
    staff_space: float,
    kind: str = "music",
) -> GlyphMatch | None:
    width = shape.box.width / staff_space
    height = shape.box.height / staff_space
    if width < 0.15 or height < 0.15 or width > 10 or height > 10:
        return None
    bits: int | None = None
    best: GlyphMatch | None = None
    for template in _load_templates()[kind]:
        scale = math.sqrt((width / template.width) * (height / template.height))
        aspect = abs(math.log((width / template.width) / (height / template.height)))
        if not SMALLEST_SCALE <= scale <= LARGEST_SCALE or aspect > 0.6:
            continue
        if bits is None:
            bits = rasterize(shape.contours, shape.box)
        confidence = (
            overlap_ratio(bits, template.bits)
            - ASPECT_PENALTY * aspect
            - SCALE_PENALTY * abs(math.log(scale))
        )
        if best is None or confidence > best.confidence:
            anchor_y = shape.box.y0 - template.top * shape.box.height / template.height
            best = GlyphMatch(template.name, confidence, scale, anchor_y)
    return best if best is not None and best.confidence >= MUSIC_THRESHOLD else None


def classify_character(shape: Shape, allowed: Sequence[str] | None = None) -> str | None:
    if shape.character and shape.character.isascii() and shape.character.strip():
        return shape.character
    return _closest_character(shape, allowed, overlap_ratio, TEXT_THRESHOLD)


def classify_thin_character(shape: Shape) -> str | None:
    return _closest_character(shape, None, tolerant_overlap_ratio, THIN_TEXT_THRESHOLD)


def _closest_character(
    shape: Shape,
    allowed: Sequence[str] | None,
    similarity: Callable[[int, int], float],
    threshold: float,
) -> str | None:
    if shape.box.height <= 0 or shape.box.width <= 0:
        return None
    bits = rasterize(shape.contours, shape.box)
    aspect_ratio = shape.box.width / shape.box.height
    best_name: str | None = None
    best_confidence = threshold
    for template in _load_templates()["text"]:
        if allowed is not None and template.name not in allowed:
            continue
        aspect = abs(math.log(aspect_ratio / (template.width / template.height)))
        if aspect > 0.6:
            continue
        confidence = similarity(bits, template.bits) - ASPECT_PENALTY * aspect
        if confidence > best_confidence:
            best_name, best_confidence = template.name, confidence
    return best_name
