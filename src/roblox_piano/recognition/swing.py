#stellovate

from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict
from collections.abc import Iterable, Sequence
from fractions import Fraction

from roblox_piano.recognition.notation import MarkKind
from roblox_piano.recognition.written_line import WrittenLine

OFF_BEAT = Fraction(1, 2)
SWUNG_OFF_BEAT = Fraction(2, 3)


def is_swung(line: WrittenLine, bar: int) -> bool:
    switches = [
        (time, mark.kind is MarkKind.SWING)
        for time, mark in line.marks
        if mark.kind in (MarkKind.SWING, MarkKind.STRAIGHT) and time <= line.starts[bar]
    ]
    return switches[-1][1] if switches else False


class SwingFeel:
    def __init__(
        self,
        swung_bars: Sequence[bool],
        measure_ends: Sequence[Fraction],
        onsets: Iterable[Fraction],
    ) -> None:
        self._swung_bars = swung_bars
        self._measure_ends = measure_ends
        self._divisions: defaultdict[Fraction, set[Fraction]] = defaultdict(set)
        if any(swung_bars):
            for onset in onsets:
                beat, offset = self._locate(onset)
                self._divisions[beat].add(offset)

    def move(self, time: Fraction) -> Fraction:
        if not self._is_swinging(time):
            return time
        beat, offset = self._locate(time)
        is_straight_pair = self._divisions[beat] <= {Fraction(0), OFF_BEAT}
        return beat + SWUNG_OFF_BEAT if offset == OFF_BEAT and is_straight_pair else time

    def _is_swinging(self, time: Fraction) -> bool:
        return self._swung_bars[self._bar_at(time)]

    def _locate(self, time: Fraction) -> tuple[Fraction, Fraction]:
        offset = (time - self._measure_ends[self._bar_at(time)]) % 1
        return time - offset, offset

    def _bar_at(self, time: Fraction) -> int:
        return min(bisect_right(self._measure_ends, time), len(self._measure_ends) - 1)
