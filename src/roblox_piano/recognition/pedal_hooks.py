#stellovate

from __future__ import annotations

from collections.abc import Sequence

from roblox_piano.recognition.geometry import Box

HOOK_TOLERANCE = 0.2
SHORTEST_PEDAL_LINE = 4.0
TALLEST_HOOK = 2.0


def is_pedal_hook(line: Box, level_lines: Sequence[Box], floor: float, space: float) -> bool:
    """Tell the upright end of a pedal line from a stem that starts at the same note."""
    if line.y1 < floor + space or line.height > TALLEST_HOOK * space:
        return False
    reach = HOOK_TOLERANCE * space
    return any(
        level.width > SHORTEST_PEDAL_LINE * space
        and abs(level.center_y - line.y1) < reach
        and min(abs(level.x0 - line.center_x), abs(level.x1 - line.center_x)) < reach
        for level in level_lines
    )
