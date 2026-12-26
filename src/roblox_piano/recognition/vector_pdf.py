#stellovate

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pymupdf

from roblox_piano.recognition.errors import UnreadablePdfError, UnsupportedSheetError
from roblox_piano.recognition.measure_reader import MeasureReader
from roblox_piano.recognition.page_shapes import extract_page_shapes
from roblox_piano.recognition.performance import perform
from roblox_piano.recognition.staves import System, find_staves, group_systems
from roblox_piano.recognition.symbol_finder import SymbolFinder
from roblox_piano.recognition.system_shapes import SystemLimits
from roblox_piano.score.model import Score


def read_vector_pdf(path: Path) -> Score:
    open_document: Any = pymupdf.open
    try:
        document = open_document(path)
    except (pymupdf.FileDataError, pymupdf.EmptyFileError) as error:
        raise UnreadablePdfError(f"{path.name} is damaged or is not a PDF.") from error
    with document:
        if not document.is_pdf:
            raise UnreadablePdfError(f"{path.name} is not a PDF.")
        if document.needs_pass:
            raise UnreadablePdfError(f"{path.name} is locked with a password.")
        reader = MeasureReader()
        picture_pages: list[int] = []
        blank_pages: list[int] = []
        for index in range(document.page_count):
            page = document[index]
            page.remove_rotation()
            shapes = extract_page_shapes(page)
            systems = group_systems(find_staves(shapes), shapes)
            if not systems:
                is_picture = bool(page.get_images())
                if is_picture and reader.measures:
                    raise UnsupportedSheetError(
                        f"Page {index + 1} of {path.name} is a picture after drawn music."
                    )
                (picture_pages if is_picture else blank_pages).append(index + 1)
                continue
            limits = _system_limits(systems, shapes.height)
            for system, limit in zip(systems, limits):
                reader.read_system(SymbolFinder(shapes, system, limit).find())
        title = (document.metadata or {}).get("title") or path.stem
        has_drawn_music = len(picture_pages) + len(blank_pages) < document.page_count
    if not has_drawn_music and not picture_pages:
        raise UnreadablePdfError(f"There is no sheet music in {path.name}.")
    if not any(measure.heads for measure in reader.measures):
        raise UnsupportedSheetError(f"No notes could be read from {path.name}.")
    warnings = [
        *(f"Page {number} is a picture and was skipped." for number in picture_pages),
        *(f"Page {number} has no music on it and was skipped." for number in blank_pages),
        *reader.warnings,
    ]
    return perform(title.strip(), reader.measures, warnings)


def _system_limits(systems: Sequence[System], page_height: float) -> list[SystemLimits]:
    limits: list[SystemLimits] = []
    for index, system in enumerate(systems):
        reach_top = systems[index - 1].bottom if index > 0 else 0.0
        reach_bottom = systems[index + 1].top if index + 1 < len(systems) else page_height
        limits.append(
            SystemLimits(
                (reach_top + system.top) / 2 if index > 0 else 0.0,
                (system.bottom + reach_bottom) / 2 if index + 1 < len(systems) else page_height,
                reach_top,
                reach_bottom,
            )
        )
    return limits
