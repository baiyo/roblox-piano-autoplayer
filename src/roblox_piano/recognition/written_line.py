#stellovate

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction

from roblox_piano.recognition.notation import Mark, MarkKind

TimedMark = tuple[Fraction, Mark]


@dataclass(frozen=True)
class WrittenBar:
    length: Fraction
    marks: Sequence[TimedMark]


@dataclass(frozen=True, eq=False)
class WrittenLine:
    """Bars in the order they are first reached, so a bar never sees what a repeat played before it.

    A second ending or a coda gets its own line, which starts with the bars that lead to it.
    """

    starts: dict[int, Fraction]
    marks: tuple[TimedMark, ...]
    end: Fraction


def line_of_each_bar(order: Sequence[int], bars: Sequence[WrittenBar]) -> dict[int, WrittenLine]:
    paths: list[list[int]] = [[]]
    path_of: dict[int, list[int]] = {}
    previous: int | None = None
    for bar in order:
        if bar not in path_of:
            path = paths[0] if previous is None else path_of[previous]
            if previous is not None and path[-1] != previous:
                path = path[: path.index(previous) + 1]
                paths.append(path)
            path.append(bar)
            path_of[bar] = path
        previous = bar
    lines = {id(path): _lay_out(path, bars) for path in paths}
    return {bar: lines[id(path)] for bar, path in path_of.items()}


def _lay_out(path: Sequence[int], bars: Sequence[WrittenBar]) -> WrittenLine:
    starts: dict[int, Fraction] = {}
    marks: list[TimedMark] = []
    time = Fraction(0)
    for bar in path:
        starts[bar] = time
        marks.extend((time + offset, mark) for offset, mark in _marks_within(bar, bars))
        time += bars[bar].length
    return WrittenLine(starts, tuple(marks), time)


def _marks_within(bar: int, bars: Sequence[WrittenBar]) -> list[TimedMark]:
    """A hairpin that ends on the next barline ends in this bar, wherever the song goes next."""
    own = [item for item in bars[bar].marks if bar == 0 or not _is_end_on_barline(item)]
    following = bars[bar + 1].marks if bar + 1 < len(bars) else ()
    ends = [(bars[bar].length, mark) for time, mark in following if _is_end_on_barline((time, mark))]
    return [*own, *ends]


def _is_end_on_barline(item: TimedMark) -> bool:
    time, mark = item
    return time == 0 and mark.kind is MarkKind.LOUDNESS_CHANGE_END
