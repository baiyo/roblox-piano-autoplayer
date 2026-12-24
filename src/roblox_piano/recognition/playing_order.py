#stellovate

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from roblox_piano.recognition.notation import Measure, NavigationKind

LONGEST_PLAYTHROUGH = 5000


@dataclass(frozen=True)
class Jump:
    """Where a D.S. or D.C. leaves, where it lands, and where it goes on or stops."""

    last: int
    target: int
    stop: int
    coda: int | None


def playing_order(measures: Sequence[Measure]) -> list[int]:
    jump = _find_jump(measures)
    if jump is None:
        return _order_with_repeats(measures)
    order = _order_with_repeats(measures[: jump.last + 1])
    order.extend(_order_after_jump(measures, range(jump.target, jump.stop)))
    if jump.coda is not None:
        order.extend(_order_after_jump(measures, range(jump.coda, len(measures))))
    return order


def _find_jump(measures: Sequence[Measure]) -> Jump | None:
    leaves = _bars_with(measures, NavigationKind.DAL_SEGNO, NavigationKind.DA_CAPO)
    if not leaves:
        return None
    last = leaves[0]
    target = 0
    if NavigationKind.DAL_SEGNO in measures[last].navigation:
        signs = [index for index in _bars_with(measures, NavigationKind.SEGNO) if index <= last]
        if not signs:
            return None
        target = signs[-1]
    exits = [index + 1 for index in _bars_with(measures, NavigationKind.TO_CODA)]
    codas = _bars_with(measures, NavigationKind.CODA)
    if not exits and len(codas) > 1:
        exits = codas[:1]
        codas = codas[1:]
    exits = [index for index in exits if target < index <= last + 1]
    codas = [index for index in codas if index > last]
    if exits and codas:
        return Jump(last, target, exits[-1], codas[0])
    endings = [index for index in _bars_with(measures, NavigationKind.FINE) if index >= target]
    return Jump(last, target, endings[0] + 1 if endings else len(measures), None)


def _bars_with(measures: Sequence[Measure], *kinds: NavigationKind) -> list[int]:
    return [
        index
        for index, measure in enumerate(measures)
        if not measure.navigation.isdisjoint(kinds)
    ]


def _order_after_jump(measures: Sequence[Measure], section: range) -> list[int]:
    return [index for index in section if not _has_later_ending(measures, index)]


def _has_later_ending(measures: Sequence[Measure], index: int) -> bool:
    passes = measures[index].passes
    following = next((item.passes for item in measures[index:] if item.passes != passes), None)
    return bool(passes) and bool(following)


def _order_with_repeats(measures: Sequence[Measure]) -> list[int]:
    order: list[int] = []
    index = 0
    section_start = 0
    current_pass = 1
    finished: set[int] = set()
    while index < len(measures) and len(order) < LONGEST_PLAYTHROUGH:
        measure = measures[index]
        if measure.starts_repeat and index != section_start:
            section_start = index
            current_pass = 1
        elif not measure.passes and index > 0 and index - 1 in finished:
            section_start = index
            current_pass = 1
        if measure.passes and current_pass not in measure.passes:
            index += 1
            continue
        order.append(index)
        if measure.ends_repeat and index not in finished:
            total_passes = max(measure.passes, default=1) + 1
            if current_pass < total_passes:
                current_pass += 1
                if current_pass == total_passes:
                    finished.add(index)
                index = section_start
                continue
        index += 1
    return order
