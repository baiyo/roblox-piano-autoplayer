#stellovate

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from roblox_piano.recognition.notation import Event, StemDirection

COLUMN_WIDTH = 0.9
SHARED_COLUMN_WIDTH = 1.8
DISPLACED_COLUMN_WIDTH = 1.9


@dataclass(frozen=True)
class Column:
    x: float
    events: tuple[Event, ...]


def group_columns(events: Sequence[Event], space: float, width: float = COLUMN_WIDTH) -> list[Column]:
    groups: list[list[Event]] = []
    for event in sorted(events, key=lambda item: item.x):
        if groups and _shares_column(groups[-1], event, space, width):
            groups[-1].append(event)
        else:
            groups.append([event])
    return [Column(group[0].x, tuple(group)) for group in groups]


def _shares_column(group: Sequence[Event], event: Event, space: float, width: float) -> bool:
    distance = event.x - group[0].x
    if distance < COLUMN_WIDTH * space:
        return True
    if distance >= width * space:
        return False
    directions = {member.stem for member in group if member.staff == event.staff}
    return bool(directions) and StemDirection.NONE not in directions | {event.stem} and (
        event.stem not in directions
    )
