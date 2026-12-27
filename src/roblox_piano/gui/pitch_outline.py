#stellovate

from __future__ import annotations

from roblox_piano.playback.scheduler import KeyAction, Schedule

PitchSpan = tuple[float, float]


def pitch_outline(schedule: Schedule, column_count: int) -> tuple[PitchSpan | None, ...]:
    """Give the lowest and highest note of each slice of the song, from 0 (deepest) to 1."""
    presses = [event for event in schedule.events if event.action is KeyAction.PRESS]
    if not presses:
        return (None,) * column_count
    lowest = min(event.midi_pitch for event in presses)
    pitch_range = max(event.midi_pitch for event in presses) - lowest or 1
    columns: list[PitchSpan | None] = [None] * column_count
    for event in presses:
        ratio = event.time_seconds / schedule.duration_seconds
        index = min(int(ratio * column_count), column_count - 1)
        height = (event.midi_pitch - lowest) / pitch_range
        low, high = columns[index] or (height, height)
        columns[index] = (min(low, height), max(high, height))
    return tuple(columns)
