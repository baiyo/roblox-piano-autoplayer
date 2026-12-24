#stellovate

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from roblox_piano.recognition.geometry import Box, merge_boxes
from roblox_piano.recognition.page_shapes import PageShapes

MINIMUM_STAFF_SPACES = 8.0
LARGEST_LINE_THICKNESS = 1.6
STEM_THICKNESS = 0.3
BARLINE_THICKNESS = 0.75
SAME_COLUMN = 0.2
SAME_LINE_GAP = 0.3


@dataclass(frozen=True)
class Staff:
    x0: float
    x1: float
    top: float
    space: float

    @property
    def bottom(self) -> float:
        return self.top + 4 * self.space

    def position_of(self, y: float) -> int:
        return round((self.bottom - y) / (self.space / 2))

    def y_of(self, position: int) -> float:
        return self.bottom - position * self.space / 2


@dataclass(frozen=True)
class System:
    staves: tuple[Staff, ...]

    @property
    def top(self) -> float:
        return self.staves[0].top

    @property
    def bottom(self) -> float:
        return self.staves[-1].bottom

    @property
    def space(self) -> float:
        return self.staves[0].space


@dataclass(frozen=True)
class RuledLines:
    horizontal: tuple[Box, ...]
    vertical: tuple[Box, ...]


def collect_ruled_lines(page: PageShapes, staff_space: float) -> RuledLines:
    horizontal: list[Box] = []
    vertical: list[Box] = []
    for segment in page.segments:
        box = segment.box
        if box.height <= 0.1 * staff_space and box.width > 0:
            horizontal.append(box)
        elif box.width <= 0.1 * staff_space and box.height > 0:
            half = segment.thickness / 2
            vertical.append(Box(box.x0 - half, box.y0, box.x1 + half, box.y1))
    for shape in page.shapes:
        box = shape.box
        if shape.is_curved and min(box.width, box.height) > STEM_THICKNESS * staff_space:
            continue
        if box.height <= STEM_THICKNESS * staff_space and box.width >= 0.6 * staff_space:
            horizontal.append(box)
        elif box.width <= BARLINE_THICKNESS * staff_space and box.height >= 1.2 * staff_space:
            if len(shape.contours[0]) <= 5 or box.width <= STEM_THICKNESS * staff_space:
                vertical.append(box)
    return RuledLines(tuple(horizontal), tuple(_merge_vertical(vertical)))


def find_staves(page: PageShapes) -> list[Staff]:
    lines = _long_horizontal_lines(page)
    staves: list[Staff] = []
    used: set[int] = set()
    for first in range(len(lines)):
        if first in used:
            continue
        members = _five_line_group(lines, first, used)
        if members is None:
            continue
        used.update(members)
        group = [lines[index] for index in members]
        staves.append(
            Staff(
                min(line.x0 for line in group),
                max(line.x1 for line in group),
                group[0].center_y,
                (group[4].center_y - group[0].center_y) / 4,
            )
        )
    return staves


def group_systems(staves: Sequence[Staff], page: PageShapes) -> list[System]:
    systems: list[list[Staff]] = []
    ordered = sorted(staves, key=lambda staff: staff.top)
    if not ordered:
        return []
    verticals = collect_ruled_lines(page, ordered[0].space).vertical
    for staff in ordered:
        if systems and _are_joined(systems[-1][-1], staff, verticals):
            systems[-1].append(staff)
        else:
            systems.append([staff])
    return [System(tuple(members)) for members in systems]


def _long_horizontal_lines(page: PageShapes) -> list[Box]:
    rows: dict[int, list[Box]] = defaultdict(list)
    candidates = [segment.box for segment in page.segments]
    candidates.extend(
        shape.box for shape in page.shapes if shape.box.height <= LARGEST_LINE_THICKNESS
    )
    for box in sorted(candidates, key=lambda item: item.x0):
        if box.height <= LARGEST_LINE_THICKNESS and box.width > 4 * max(box.height, 0.5):
            rows[round(box.center_y * 5)].append(box)
    lines: list[Box] = []
    for row in sorted(rows):
        merged: list[Box] = []
        for box in rows[row]:
            if merged and box.x0 <= merged[-1].x1 + 1.0:
                last = merged[-1]
                merged[-1] = Box(last.x0, last.y0, max(last.x1, box.x1), last.y1)
            else:
                merged.append(box)
        lines.extend(line for line in merged if line.width > 30)
    unique: list[Box] = []
    for line in sorted(lines, key=lambda item: item.center_y):
        duplicate = any(
            abs(line.center_y - other.center_y) < 0.6 and abs(line.x0 - other.x0) < 2
            for other in unique[-4:]
        )
        if not duplicate:
            unique.append(line)
    return unique


def _five_line_group(lines: Sequence[Box], first: int, used: set[int]) -> list[int] | None:
    base = lines[first]
    aligned = [
        index
        for index in range(first + 1, len(lines))
        if index not in used
        and abs(lines[index].x0 - base.x0) < 3
        and abs(lines[index].x1 - base.x1) < 3
    ]
    if len(aligned) < 4:
        return None
    members = [first, *aligned[:4]]
    gaps = [
        lines[lower].center_y - lines[upper].center_y
        for upper, lower in zip(members, members[1:])
    ]
    average = sum(gaps) / 4
    is_regular = all(abs(gap - average) < 0.12 * average for gap in gaps)
    is_plausible = 1.5 <= average <= 25 and base.width >= MINIMUM_STAFF_SPACES * average
    return members if is_regular and is_plausible else None


def _merge_vertical(lines: Sequence[Box]) -> list[Box]:
    columns: list[list[Box]] = []
    for line in sorted(lines, key=lambda item: item.center_x):
        if columns and line.center_x - columns[-1][0].center_x < SAME_COLUMN:
            columns[-1].append(line)
        else:
            columns.append([line])
    merged: list[Box] = []
    for column in columns:
        ordered = sorted(column, key=lambda item: item.y0)
        current = ordered[0]
        for line in ordered[1:]:
            if line.y0 <= current.y1 + SAME_LINE_GAP:
                current = merge_boxes([current, line])
            else:
                merged.append(current)
                current = line
        merged.append(current)
    return merged


def _are_joined(upper: Staff, lower: Staff, verticals: Sequence[Box]) -> bool:
    tolerance = 0.3 * upper.space
    return any(
        line.y0 <= upper.top + tolerance
        and line.y1 >= lower.bottom - tolerance
        and (line.center_x < upper.x0 + upper.space or line.center_x > upper.x1 - upper.space)
        for line in verticals
    )
