#stellovate

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction

from roblox_piano.recognition.beam_groups import beam_groups
from roblox_piano.recognition.notation import Event
from roblox_piano.recognition.written_lengths import TRIPLET

SMALLEST_GROUP = 3


def is_hidden_triplet_bar(events: Sequence[Event], length: Fraction, meter: Fraction) -> bool:
    """A bar of unmarked triplets lasts half as long again and is mostly beamed in threes."""
    if length * TRIPLET != meter:
        return False
    sizes = [len(group) for group in beam_groups([event for event in events if event.heads])]
    grouped = [size for size in sizes if size >= SMALLEST_GROUP]
    in_threes = [size for size in grouped if size % SMALLEST_GROUP == 0]
    return 2 * len(in_threes) > len(grouped)
