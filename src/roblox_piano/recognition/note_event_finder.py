#stellovate

from __future__ import annotations

import re
from collections.abc import Sequence
from fractions import Fraction

from roblox_piano.recognition.beam_shapes import Stem, beam_height
from roblox_piano.recognition.dot_counter import DotCounter
from roblox_piano.recognition.notation import Event, NoteHead, StemDirection
from roblox_piano.recognition.page_shapes import Shape
from roblox_piano.recognition.shared_stems import HALF, OPPOSITE, split_held_heads
from roblox_piano.recognition.system_shapes import SystemShapes

FLAG_LEVELS = {
    "flag8th": 1,
    "flag16th": 2,
    "flag32nd": 3,
    "flag64th": 4,
    "flag128th": 5,
    "flag256th": 6,
}
BREVE = Fraction(8)
LOOSE_CHORD_WIDTHS = 1.2


class NoteEventFinder:
    def __init__(self, page: SystemShapes, dots: DotCounter) -> None:
        self._page = page
        self._space = page.space
        self._dots = dots

    def find(
        self,
        heads: Sequence[NoteHead],
        stems: Sequence[Stem],
        beams: Sequence[Shape],
        warnings: list[str],
    ) -> list[Event]:
        events: list[Event] = []
        stemmed: set[int] = set()
        for stem in stems:
            levels, members, flag_edge = self._stem_levels(stem, beams)
            for staff in sorted({head.staff for head in stem.heads}):
                attached = tuple(head for head in stem.heads if head.staff == staff)
                stemmed.update(id(head) for head in attached)
                mates = [
                    mate
                    for mate in stems
                    if members and any(beam_height(beams[i], mate, self._space) for i in members)
                ]
                held, attached = split_held_heads(stem, attached, mates)
                if held:
                    x = stem.x - held[0].box.width if stem.direction is StemDirection.UP else stem.x
                    length = HALF * self._dots.factor_for_heads(held, flag_edge)
                    events.append(Event(x, staff, length, held, OPPOSITE[stem.direction]))
                base = min(head.base_duration for head in attached)
                is_shared = bool(held) and base == HALF
                if is_shared:
                    base = Fraction(1)
                duration = base / 2**levels if base <= 1 else base
                if base == BREVE:
                    duration = 2 * BREVE
                width = attached[0].box.width
                x = stem.x - width if stem.direction is StemDirection.UP else stem.x
                events.append(
                    Event(
                        x,
                        staff,
                        duration
                        * (1 if is_shared else self._dots.factor_for_heads(attached, flag_edge)),
                        attached,
                        stem.direction,
                        members,
                        all(head.is_grace for head in attached),
                    )
                )
        loose = sorted(
            (head for head in heads if id(head) not in stemmed),
            key=lambda head: (head.staff, head.box.x0),
        )
        clusters: list[list[NoteHead]] = []
        for head in loose:
            last = clusters[-1][0] if clusters else None
            if (
                last is not None
                and last.staff == head.staff
                and head.box.x0 - last.box.x0 < LOOSE_CHORD_WIDTHS * last.box.width
                and head.base_duration == last.base_duration
            ):
                clusters[-1].append(head)
            else:
                clusters.append([head])
        for cluster in clusters:
            if cluster[0].base_duration <= 2:
                warnings.append("a note without a stem was read as is")
            attached = tuple(cluster)
            events.append(
                Event(
                    cluster[0].box.x0,
                    cluster[0].staff,
                    cluster[0].base_duration * self._dots.factor_for_heads(attached),
                    attached,
                    is_grace=all(head.is_grace for head in attached),
                )
            )
        return events

    def _stem_levels(
        self,
        stem: Stem,
        beams: Sequence[Shape],
    ) -> tuple[int, frozenset[int], float]:
        heights: list[float] = []
        members: set[int] = set()
        for index, beam in enumerate(beams):
            height = beam_height(beam, stem, self._space)
            if height is None:
                continue
            members.add(index)
            if all(abs(height - other) > 0.3 * self._space for other in heights):
                heights.append(height)
        flag_level = 0
        flag_edge = stem.x
        for glyph in self._page.glyphs:
            level = FLAG_LEVELS.get(re.sub(r"(Up|Down)$", "", glyph.name))
            if level is None or abs(glyph.box.x0 - stem.x) > 0.35 * self._space:
                continue
            if glyph.box.y0 - 0.5 * self._space <= stem.free_end <= glyph.box.y1 + 0.5 * self._space:
                self._page.use(glyph.shape)
                flag_level = max(flag_level, level)
                flag_edge = max(flag_edge, glyph.box.x1)
        return max(len(heights), flag_level), frozenset(members), flag_edge
