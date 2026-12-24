#stellovate

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from roblox_piano.recognition.beam_shapes import Stem
from roblox_piano.recognition.notation import NoteHead, StemDirection


def drop_neighbour_heads(stems: Sequence[Stem]) -> list[Stem]:
    """Tight notes touch the next stem too: keep each head only on the stem at its proper side."""
    owned: dict[StemDirection, set[int]] = {StemDirection.UP: set(), StemDirection.DOWN: set()}
    for stem in stems:
        owned[stem.direction].update(id(head) for head in stem.heads if _is_proper(head, stem))
    kept: list[Stem] = []
    for stem in stems:
        heads = tuple(
            head
            for head in stem.heads
            if _is_proper(head, stem) or id(head) not in owned[stem.direction]
        )
        kept.append(replace(stem, heads=heads) if heads else stem)
    return kept


def _is_proper(head: NoteHead, stem: Stem) -> bool:
    is_left_of_head = abs(stem.x - head.box.x0) < abs(stem.x - head.box.x1)
    return is_left_of_head is (stem.direction is StemDirection.DOWN)
