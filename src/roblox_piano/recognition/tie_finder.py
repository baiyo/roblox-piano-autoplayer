#stellovate

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from roblox_piano.recognition.geometry import polygon_area
from roblox_piano.recognition.notation import NoteHead, SystemNotation
from roblox_piano.recognition.page_shapes import Shape
from roblox_piano.recognition.system_shapes import SystemShapes

TIE_TIP_GAP = 0.7
NARROWEST_TIE = 0.8
NARROWEST_GRACE_TIE = 0.45
TieLink = tuple[float, float, int, NoteHead, NoteHead]


@dataclass(frozen=True)
class HalfTieLink:
    distance: float
    arc_index: int
    head: NoteHead


class TieFinder:
    def __init__(self, page: SystemShapes) -> None:
        self._page = page
        self._space = page.space

    def attach(self, heads: Sequence[NoteHead], notation: SystemNotation) -> None:
        if not notation.events:
            return
        first_x = min(event.x for event in notation.events)
        last_bar = notation.barlines[-1].x if notation.barlines else notation.x1
        arcs = [shape for shape in self._page.shapes if self._is_arc(shape)]
        links: list[TieLink] = []
        outgoing: list[HalfTieLink] = []
        incoming: list[HalfTieLink] = []
        for index, arc in enumerate(arcs):
            left, right = min(arc.contours[0]), max(arc.contours[0])
            starts = [head for head in heads if self._arc_leaves(head, left)]
            ends = [head for head in heads if self._arc_arrives(head, right)]
            links.extend(
                (
                    round(b.box.x0 - a.box.x0, 1),
                    abs(a.box.center_y - left[1]) + abs(b.box.center_y - right[1]),
                    index,
                    a,
                    b,
                )
                for a in starts
                for b in ends
                if a.staff == b.staff
                and a.position == b.position
                and a.box.x1 < b.box.x0
                and (a.is_grace or arc.box.width >= NARROWEST_TIE * self._space)
            )
            if any(link[2] == index for link in links):
                continue
            if starts and right[0] > last_bar - 2 * self._space:
                outgoing.extend(self._half_tie_links(index, arc, left[1], starts))
            elif ends and left[0] < first_x:
                reached = {id(head) for head in ends}
                chord = [
                    head
                    for event in notation.events
                    if any(id(head) in reached for head in event.heads)
                    for head in event.heads
                    if self._arc_arrives(head, (right[0] + self._space, right[1]))
                ]
                incoming.extend(self._half_tie_links(index, arc, right[1], [*ends, *chord]))
        for head in _pair_half_ties(outgoing):
            head.starts_tie = True
        for head in _pair_half_ties(incoming):
            head.ends_tie = True
        for link in _match_ties(sorted(links, key=lambda link: link[:3])):
            _, _, index, start, end = link
            start.starts_tie = True
            end.ends_tie = True
            self._page.use(arcs[index])

    def _half_tie_links(
        self,
        arc_index: int,
        arc: Shape,
        tip_y: float,
        heads: Sequence[NoteHead],
    ) -> list[HalfTieLink]:
        side = 1 if tip_y > arc.box.center_y else -1
        outside_y = tip_y + side * TIE_TIP_GAP * self._space
        return [
            HalfTieLink(
                min(abs(head.box.center_y - tip_y), abs(head.box.center_y - outside_y)),
                arc_index,
                head,
            )
            for head in heads
        ]

    def _is_arc(self, shape: Shape) -> bool:
        if not shape.is_curved or self._page.is_used(shape) or shape.character:
            return False
        if shape.box.width < NARROWEST_GRACE_TIE * self._space:
            return False
        is_flat = shape.box.height < max(shape.box.width, NARROWEST_TIE * self._space)
        average = polygon_area(shape.contours[0]) / shape.box.width / self._space
        return len(shape.contours) == 1 and 0.02 < average < 0.35 and is_flat

    def _arc_leaves(self, head: NoteHead, left: tuple[float, float]) -> bool:
        return (
            head.box.center_x - 0.3 * self._space <= left[0] <= head.box.x1 + 1.5 * self._space
            and abs(head.box.center_y - left[1]) < 1.4 * self._space
        )

    def _arc_arrives(self, head: NoteHead, right: tuple[float, float]) -> bool:
        return (
            head.box.x0 - 1.5 * self._space <= right[0] <= head.box.center_x + 0.3 * self._space
            and abs(head.box.center_y - right[1]) < 1.4 * self._space
        )


def _pair_half_ties(links: Sequence[HalfTieLink]) -> list[NoteHead]:
    paired: list[NoteHead] = []
    used_arcs: set[int] = set()
    for link in sorted(links, key=lambda item: item.distance):
        if link.arc_index not in used_arcs and not any(link.head is head for head in paired):
            used_arcs.add(link.arc_index)
            paired.append(link.head)
    return paired


def _match_ties(links: Sequence[TieLink]) -> list[TieLink]:
    """Give every arc its own pair of heads, moving earlier choices when that frees a pair."""
    by_arc: dict[int, list[TieLink]] = {}
    owners: dict[tuple[int, int], TieLink] = {}
    joined: set[int] = set()
    for link in links:
        by_arc.setdefault(link[2], []).append(link)
        if link[2] not in joined and _pair_of(link) not in owners:
            joined.add(link[2])
            owners[_pair_of(link)] = link

    def claim(arc_index: int, visited: set[tuple[int, int]]) -> bool:
        for link in by_arc[arc_index]:
            pair = _pair_of(link)
            if pair in visited:
                continue
            visited.add(pair)
            owner = owners.get(pair)
            if owner is None or claim(owner[2], visited):
                owners[pair] = link
                return True
        return False

    for arc_index in by_arc:
        if arc_index not in joined:
            claim(arc_index, set())
    return list(owners.values())


def _pair_of(link: TieLink) -> tuple[int, int]:
    return id(link[3]), id(link[4])
