#stellovate

from __future__ import annotations

from collections.abc import Sequence

from roblox_piano.recognition.notation import Event


def beam_groups(events: Sequence[Event]) -> list[list[Event]]:
    """Return the notes that hang together on beams, each group from left to right."""
    groups: list[tuple[set[int], list[Event]]] = []
    for event in sorted(events, key=lambda item: item.x):
        joined = [group for group in groups if group[0] & event.beams]
        groups = [group for group in groups if not group[0] & event.beams]
        beams = set(event.beams).union(*(group[0] for group in joined))
        members = [member for group in joined for member in group[1]] + [event]
        groups.append((beams, members))
    return [members for _, members in groups]
