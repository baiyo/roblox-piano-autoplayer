#stellovate

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction

from roblox_piano.recognition.beam_shapes import Stem
from roblox_piano.recognition.notation import NoteHead, StemDirection

HALF = Fraction(2)
OPPOSITE = {StemDirection.UP: StemDirection.DOWN, StemDirection.DOWN: StemDirection.UP}


def split_held_heads(
    stem: Stem,
    heads: Sequence[NoteHead],
    beam_mates: Sequence[Stem],
) -> tuple[tuple[NoteHead, ...], tuple[NoteHead, ...]]:
    """Return the half notes that ring on and the heads that play the beamed run.

    A half note on the stem of a beamed run is held while the run starts from the same stem.
    """
    held = tuple(head for head in heads if head.base_duration == HALF)
    is_run = any(head.base_duration < HALF for mate in beam_mates for head in mate.heads)
    if not held or not is_run:
        return (), tuple(heads)
    moving = tuple(head for head in heads if head.base_duration < HALF)
    nearest = min if stem.direction is StemDirection.DOWN else max
    return held, moving or (nearest(held, key=lambda head: head.position),)
