#stellovate

from __future__ import annotations

import re
import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass
from typing import Any

import pymupdf

from roblox_piano.recognition.geometry import (
    Box,
    Point,
    Polygon,
    bounding_box,
    flatten_cubic,
    group_nested,
)

SVG_NAMESPACE = "{http://www.w3.org/2000/svg}"
XLINK_HREF = "{http://www.w3.org/1999/xlink}href"
PATH_TOKEN = re.compile(r"[A-Za-z]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
MATRIX = re.compile(r"matrix\(([^)]*)\)")
JOIN_TOLERANCE = 0.01
LIGHT_FILL = 0.6
FEWEST_RING_CURVES = 2


@dataclass(frozen=True)
class Shape:
    contours: tuple[Polygon, ...]
    box: Box
    is_curved: bool
    character: str | None = None


@dataclass(frozen=True)
class Segment:
    start: Point
    end: Point
    thickness: float

    @property
    def box(self) -> Box:
        return bounding_box((self.start, self.end))


@dataclass(frozen=True)
class PageShapes:
    shapes: tuple[Shape, ...]
    segments: tuple[Segment, ...]
    width: float
    height: float
    rings: tuple[Box, ...] = ()


class ContourBuilder:
    def __init__(self) -> None:
        self.contours: list[tuple[Polygon, bool]] = []
        self._points: list[Point] = []
        self._is_curved = False

    def move_to(self, point: Point) -> None:
        self.finish()
        self._points = [point]

    def line_to(self, point: Point) -> None:
        self._points.append(point)

    def curve_to(self, control_a: Point, control_b: Point, end: Point) -> None:
        self._points.extend(flatten_cubic(self._points[-1], control_a, control_b, end))
        self._is_curved = True

    def continue_from(self, point: Point) -> None:
        if not self._points or _distance(self._points[-1], point) > JOIN_TOLERANCE:
            self.move_to(point)

    @property
    def position(self) -> Point:
        return self._points[-1] if self._points else (0.0, 0.0)

    def finish(self) -> None:
        if len(self._points) > 2:
            self.contours.append((tuple(self._points), self._is_curved))
        self._points = []
        self._is_curved = False


def extract_page_shapes(page: pymupdf.Page) -> PageShapes:
    shapes: list[Shape] = []
    segments: list[Segment] = []
    rings: list[Box] = []
    for drawing in page.get_drawings():
        if "f" in drawing["type"] and _is_dark(drawing.get("fill")):
            shapes.extend(_filled_shapes(drawing["items"]))
        if "s" in drawing["type"] and _is_dark(drawing.get("color")):
            is_filled = "f" in drawing["type"]
            if _is_ring(drawing["items"], drawing["rect"]):
                rings.append(bounding_box(_corners(drawing["rect"])))
            items = _lone_lines(drawing["items"]) if is_filled else drawing["items"]
            segments.extend(_stroked_segments(items, float(drawing["width"] or 0)))
    shapes.extend(_font_shapes(page))
    return PageShapes(
        tuple(_without_duplicates(shapes)),
        tuple(segments),
        float(page.rect.width),
        float(page.rect.height),
        tuple(rings),
    )


def _corners(rect: Any) -> list[Point]:
    return [(float(rect.x0), float(rect.y0)), (float(rect.x1), float(rect.y1))]


def _is_ring(items: list[Any], rect: Any) -> bool:
    """A circle that is drawn with a pen, as at the silent end of a hairpin."""
    curves = [item for item in items if item[0] == "c"]
    others = [item for item in items if item[0] != "c"]
    return (
        len(curves) >= FEWEST_RING_CURVES
        and all(item[0] == "l" and item[1] == item[2] for item in others)
        and _distance(_point(items[0][1]), _point(items[-1][-1])) < JOIN_TOLERANCE
        and abs(rect.width - rect.height) < 0.1 * rect.width
    )


def _distance(first: Point, second: Point) -> float:
    return max(abs(first[0] - second[0]), abs(first[1] - second[1]))


def _is_dark(color: Any) -> bool:
    return color is None or sum(color) / len(color) < LIGHT_FILL


def _point(value: Any) -> Point:
    return float(value.x), float(value.y)


def _filled_shapes(items: list[Any]) -> list[Shape]:
    builder = ContourBuilder()
    for item in items:
        if item[0] == "l":
            builder.continue_from(_point(item[1]))
            builder.line_to(_point(item[2]))
        elif item[0] == "c":
            builder.continue_from(_point(item[1]))
            builder.curve_to(_point(item[2]), _point(item[3]), _point(item[4]))
        elif item[0] == "re":
            rect = item[1]
            builder.move_to((float(rect.x0), float(rect.y0)))
            builder.line_to((float(rect.x1), float(rect.y0)))
            builder.line_to((float(rect.x1), float(rect.y1)))
            builder.line_to((float(rect.x0), float(rect.y1)))
        elif item[0] == "qu":
            quad = item[1]
            builder.move_to(_point(quad.ul))
            builder.line_to(_point(quad.ur))
            builder.line_to(_point(quad.lr))
            builder.line_to(_point(quad.ll))
    builder.finish()
    return _shapes_from_contours(builder.contours)


def _shapes_from_contours(
    contours: list[tuple[Polygon, bool]],
    character: str | None = None,
) -> list[Shape]:
    curved = {polygon for polygon, is_curved in contours if is_curved}
    return [
        Shape(
            tuple(group),
            bounding_box(group[0]),
            any(polygon in curved for polygon in group),
            character,
        )
        for group in group_nested([polygon for polygon, _ in contours])
    ]


def _lone_lines(items: list[Any]) -> list[Any]:
    lone: list[Any] = []
    for index, item in enumerate(items):
        if item[0] != "l":
            continue
        previous_end = _point(items[index - 1][-1]) if index and items[index - 1][0] in "lc" else None
        following = items[index + 1] if index + 1 < len(items) else None
        next_start = _point(following[1]) if following and following[0] in "lc" else None
        is_joined_before = previous_end is not None and _distance(previous_end, _point(item[1])) < JOIN_TOLERANCE
        is_joined_after = next_start is not None and _distance(next_start, _point(item[2])) < JOIN_TOLERANCE
        if not is_joined_before and not is_joined_after:
            lone.append(item)
    return lone


def _stroked_segments(items: list[Any], thickness: float) -> list[Segment]:
    segments: list[Segment] = []
    for item in items:
        if item[0] == "l":
            segments.append(Segment(_point(item[1]), _point(item[2]), thickness))
        elif item[0] == "re":
            rect = item[1]
            is_flat = rect.height <= rect.width
            start = (rect.x0, (rect.y0 + rect.y1) / 2) if is_flat else ((rect.x0 + rect.x1) / 2, rect.y0)
            end = (rect.x1, start[1]) if is_flat else (start[0], rect.y1)
            if min(rect.width, rect.height) <= thickness:
                segments.append(Segment(start, end, thickness))
    return segments


def _font_shapes(page: pymupdf.Page) -> list[Shape]:
    render_svg: Any = page.get_svg_image
    root = ElementTree.fromstring(render_svg(text_as_path=True))
    outlines = {
        f"#{path.get('id')}": path.get("d", "")
        for path in root.iter(f"{SVG_NAMESPACE}path")
        if path.get("id", "").startswith("font_")
    }
    shapes: list[Shape] = []
    for use in root.iter(f"{SVG_NAMESPACE}use"):
        outline = outlines.get(use.get(XLINK_HREF, ""))
        matrix = MATRIX.search(use.get("transform", ""))
        if not outline or matrix is None:
            continue
        values = [float(value) for value in re.split(r"[ ,]+", matrix.group(1).strip())]
        contours = _outline_contours(outline, values)
        character = use.get("data-text") or ""
        pieces = _shapes_from_contours(contours, character)
        if character.isascii() and character.isprintable() and pieces:
            body = max(pieces, key=lambda piece: piece.box.width * piece.box.height)
            pieces = [body]
        shapes.extend(pieces)
    return shapes


def _outline_contours(outline: str, matrix: list[float]) -> list[tuple[Polygon, bool]]:
    a, b, c, d, e, f = matrix
    builder = ContourBuilder()
    tokens = PATH_TOKEN.findall(outline)
    index = 0
    command = ""
    x = y = start_x = start_y = 0.0

    def place(point_x: float, point_y: float) -> Point:
        return a * point_x + c * point_y + e, b * point_x + d * point_y + f

    argument_counts = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "Q": 4, "Z": 0}
    while index < len(tokens):
        if tokens[index].isalpha():
            command = tokens[index]
            index += 1
        count = argument_counts.get(command)
        if count is None:
            raise ValueError(f"Unsupported glyph outline command {command!r}")
        values = [float(token) for token in tokens[index : index + count]]
        index += count
        if command == "M":
            x, y = values
            start_x, start_y = x, y
            builder.move_to(place(x, y))
            command = "L"
        elif command == "Z":
            x, y = start_x, start_y
        elif command in "LHV":
            if command == "L":
                x, y = values
            elif command == "H":
                x = values[0]
            else:
                y = values[0]
            builder.line_to(place(x, y))
        elif command == "C":
            x, y = values[4], values[5]
            builder.curve_to(place(values[0], values[1]), place(values[2], values[3]), place(x, y))
        elif command == "Q":
            control_x, control_y, end_x, end_y = values
            builder.curve_to(
                place(x + 2 * (control_x - x) / 3, y + 2 * (control_y - y) / 3),
                place(end_x + 2 * (control_x - end_x) / 3, end_y + 2 * (control_y - end_y) / 3),
                place(end_x, end_y),
            )
            x, y = end_x, end_y
    builder.finish()
    return builder.contours


def _without_duplicates(shapes: list[Shape]) -> list[Shape]:
    unique: dict[tuple[int, int, int, int], Shape] = {}
    for shape in shapes:
        box = shape.box
        key = (round(box.x0 * 10), round(box.y0 * 10), round(box.x1 * 10), round(box.y1 * 10))
        unique.setdefault(key, shape)
    return list(unique.values())
