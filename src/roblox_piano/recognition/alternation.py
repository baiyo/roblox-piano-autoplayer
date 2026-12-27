#stellovate

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction

from roblox_piano.recognition.notation import NoteHead, PlacedHead


def alternating_heads(
    first: Sequence[tuple[int, NoteHead]],
    second: Sequence[tuple[int, NoteHead]],
    start: Fraction,
    end: Fraction,
    unit: Fraction,
) -> list[PlacedHead]:
    """A tremolo between two notes or chords swaps them quickly until its written time is over."""
    return [
        PlacedHead(start + index * unit, unit, pitch, head)
        for index in range(int((end - start) / unit))
        for pitch, head in (second if index % 2 else first)
    ]
