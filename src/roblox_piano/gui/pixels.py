#stellovate

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from itertools import product

SAMPLES = 4
OFFSETS = [(index + 0.5) / SAMPLES for index in range(SAMPLES)]


def sampled_color(x: int, y: int, color_at: Callable[[float, float], str]) -> str:
    """Average several points of one pixel, which keeps curves and slopes smooth."""
    colors = [color_at(x + right, y + down) for right, down in product(OFFSETS, OFFSETS)]
    channels = (
        sum(int(color[start : start + 2], 16) for color in colors) // len(colors)
        for start in (1, 3, 5)
    )
    return "#" + "".join(f"{channel:02x}" for channel in channels)


def put_pixels(root: tk.Misc, rows: list[list[str]]) -> tk.PhotoImage:
    image = tk.PhotoImage(master=root, width=len(rows[0]), height=len(rows))
    image.put(" ".join("{" + " ".join(row) + "}" for row in rows))
    return image
