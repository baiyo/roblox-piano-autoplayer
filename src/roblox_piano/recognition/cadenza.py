#stellovate

from __future__ import annotations

from collections.abc import Sequence

from roblox_piano.recognition.notation import Event

FEWEST_CADENZA_STEPS = 8


def release_cadenza(events: Sequence[Event], space: float) -> bool:
    """Give a long run of small notes its own time instead of squeezing it before the next note."""
    small = [event for event in events if event.is_grace]
    steps = {round(event.x / space) for event in small}
    if len(steps) < FEWEST_CADENZA_STEPS:
        return False
    first = min(event.x for event in small)
    last = max(event.x for event in small)
    main = [event for event in events if event.heads and not event.is_grace]
    opens_with_small_notes = all(event.x < first + space for event in main)
    is_ornament = not opens_with_small_notes and not any(first < event.x < last for event in main)
    if is_ornament:
        return False
    for event in small:
        event.is_grace = False
        for head in event.heads:
            head.is_grace = False
    return True
