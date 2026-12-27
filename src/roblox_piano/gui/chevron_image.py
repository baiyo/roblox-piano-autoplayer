#stellovate

from __future__ import annotations

import tkinter as tk

from roblox_piano.gui.pixels import put_pixels, sampled_color
from roblox_piano.gui.theme import Theme

ICON_WIDTH = 12
ICON_HEIGHT = 16
CENTER_FROM_LEFT = 4
STROKE = 1.5
ARM = 3.5


def chevron_image(root: tk.Misc, theme: Theme, is_open: bool) -> tk.PhotoImage:
    width, height = theme.px(ICON_WIDTH), theme.px(ICON_HEIGHT)
    x_center, y_center = theme.px(CENTER_FROM_LEFT), height / 2
    arm = ARM * theme.scale
    half_stroke = STROKE * theme.scale / 2

    def color_at(x: float, y: float) -> str:
        right, down = x - x_center, y - y_center
        along, across = (down, right) if is_open else (right, down)
        distance_to_tip_line = abs(along + abs(across) - arm / 2) / 2**0.5
        is_on_arm = abs(across) <= arm
        is_stroke = is_on_arm and distance_to_tip_line <= half_stroke
        return theme.muted_text if is_stroke else theme.background

    rows = [[sampled_color(x, y, color_at) for x in range(width)] for y in range(height)]
    return put_pixels(root, rows)
