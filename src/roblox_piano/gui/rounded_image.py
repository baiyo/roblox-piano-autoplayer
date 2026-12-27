#stellovate

from __future__ import annotations

import tkinter as tk
from typing import TypeVar

from roblox_piano.gui.pixels import put_pixels, sampled_color

Item = TypeVar("Item")


def rounded_image(
    root: tk.Misc,
    radius: int,
    fill: str,
    background: str,
    outline: str | None = None,
    outline_width: int = 0,
    width: int = 0,
    height: int = 0,
) -> tk.PhotoImage:
    """Draw a rounded box. Without a size it is the smallest one, ready to be stretched."""
    size = 2 * radius + 2

    def color_at(x: float, y: float) -> str:
        depth = _depth_inside(x, y, size, radius)
        if depth < 0:
            return background
        return outline if outline and depth < outline_width else fill

    rows = [
        _stretch([sampled_color(x, y, color_at) for x in range(size)], radius, width)
        for y in range(size)
    ]
    return put_pixels(root, _stretch(rows, radius, height))


def _stretch(items: list[Item], radius: int, length: int) -> list[Item]:
    extra = max(0, length - len(items))
    return items[: radius + 1] + [items[radius]] * extra + items[radius + 1 :]


def _depth_inside(x: float, y: float, size: int, radius: int) -> float:
    x_past = max(radius - x, x - (size - radius), 0.0)
    y_past = max(radius - y, y - (size - radius), 0.0)
    return radius - float((x_past**2 + y_past**2) ** 0.5)
