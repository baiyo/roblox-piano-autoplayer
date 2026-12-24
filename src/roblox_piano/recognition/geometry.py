#stellovate

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

Point = tuple[float, float]
Polygon = tuple[Point, ...]

GRID_SIZE = 24
CURVE_STEPS = 8
WHOLE_GRID = (1 << GRID_SIZE * GRID_SIZE) - 1
FIRST_COLUMN = sum(1 << (row * GRID_SIZE) for row in range(GRID_SIZE))
LAST_COLUMN = FIRST_COLUMN << (GRID_SIZE - 1)


@dataclass(frozen=True)
class Box:
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        return self.y1 - self.y0

    @property
    def center_x(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def center_y(self) -> float:
        return (self.y0 + self.y1) / 2

    def contains(self, other: Box, tolerance: float = 0.0) -> bool:
        return (
            self.x0 - tolerance <= other.x0
            and self.y0 - tolerance <= other.y0
            and self.x1 + tolerance >= other.x1
            and self.y1 + tolerance >= other.y1
        )


def bounding_box(points: Sequence[Point]) -> Box:
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return Box(min(xs), min(ys), max(xs), max(ys))


def merge_boxes(boxes: Sequence[Box]) -> Box:
    return Box(
        min(box.x0 for box in boxes),
        min(box.y0 for box in boxes),
        max(box.x1 for box in boxes),
        max(box.y1 for box in boxes),
    )


def flatten_cubic(start: Point, control_a: Point, control_b: Point, end: Point) -> list[Point]:
    points: list[Point] = []
    for step in range(1, CURVE_STEPS + 1):
        t = step / CURVE_STEPS
        u = 1 - t
        weights = (u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t)
        controls = (start, control_a, control_b, end)
        points.append(
            (
                sum(weight * point[0] for weight, point in zip(weights, controls)),
                sum(weight * point[1] for weight, point in zip(weights, controls)),
            )
        )
    return points


def polygon_area(polygon: Sequence[Point]) -> float:
    total = 0.0
    previous = polygon[-1]
    for point in polygon:
        total += previous[0] * point[1] - point[0] * previous[1]
        previous = point
    return abs(total) / 2


def row_crossings(polygon: Sequence[Point], y: float) -> list[tuple[float, int]]:
    crossings: list[tuple[float, int]] = []
    previous = polygon[-1]
    for point in polygon:
        if (previous[1] <= y) != (point[1] <= y):
            ratio = (y - previous[1]) / (point[1] - previous[1])
            x = previous[0] + ratio * (point[0] - previous[0])
            crossings.append((x, 1 if point[1] > previous[1] else -1))
        previous = point
    return crossings


def contains_point(polygon: Sequence[Point], point: Point) -> bool:
    return sum(1 for x, _ in row_crossings(polygon, point[1]) if x > point[0]) % 2 == 1


def rasterize(contours: Sequence[Polygon], box: Box) -> int:
    bits = 0
    for row in range(GRID_SIZE):
        y = box.y0 + (row + 0.5) * box.height / GRID_SIZE
        crossings = sorted(
            crossing for contour in contours for crossing in row_crossings(contour, y)
        )
        for (left, _), (right, _) in zip(crossings[::2], crossings[1::2]):
            for column in range(GRID_SIZE):
                x = box.x0 + (column + 0.5) * box.width / GRID_SIZE
                if left <= x <= right:
                    bits |= 1 << (row * GRID_SIZE + column)
    return bits


def overlap_ratio(bits_a: int, bits_b: int) -> float:
    union = (bits_a | bits_b).bit_count()
    return (bits_a & bits_b).bit_count() / union if union else 0.0


def tolerant_overlap_ratio(bits_a: int, bits_b: int) -> float:
    total = bits_a.bit_count() + bits_b.bit_count()
    near_misses = (bits_a & _grow(bits_b)).bit_count() + (bits_b & _grow(bits_a)).bit_count()
    return near_misses / total if total else 0.0


def _grow(bits: int) -> int:
    wide = bits | ((bits & ~LAST_COLUMN) << 1) | ((bits & ~FIRST_COLUMN) >> 1)
    return (wide | (wide << GRID_SIZE) | (wide >> GRID_SIZE)) & WHOLE_GRID


def group_nested(contours: Sequence[Polygon]) -> list[list[Polygon]]:
    ordered = sorted(contours, key=polygon_area, reverse=True)
    groups: list[tuple[Box, list[Polygon]]] = []
    for contour in ordered:
        box = bounding_box(contour)
        host = next(
            (
                members
                for group_box, members in groups
                if group_box.contains(box) and contains_point(members[0], contour[0])
            ),
            None,
        )
        if host is None:
            groups.append((box, [contour]))
        else:
            host.append(contour)
    return [members for _, members in groups]
