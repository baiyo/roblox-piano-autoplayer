#stellovate

from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict
from collections.abc import Iterable, Sequence
from fractions import Fraction

from roblox_piano.recognition.notation import Mark, MarkKind

OFF_BEAT = Fraction(1, 2)
SWUNG_OFF_BEAT = Fraction(2, 3)


class SwingFeel:
    def __init__(
        self,
        marks: Sequence[tuple[Fraction, Mark]],
        measure_ends: Sequence[Fraction],
        onsets: Iterable[Fraction],
    ) -> None:
        self._switches = [
            (time, mark.kind is MarkKind.SWING)
            for time, mark in sorted(marks, key=lambda item: item[0])
            if mark.kind in (MarkKind.SWING, MarkKind.STRAIGHT)
        ]
        self._measure_ends = measure_ends
        self._divisions: defaultdict[Fraction, set[Fraction]] = defaultdict(set)
        if self._switches:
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
        index = bisect_right(self._switches, time, key=lambda switch: switch[0]) - 1
        return index >= 0 and self._switches[index][1]

    def _locate(self, time: Fraction) -> tuple[Fraction, Fraction]:
        index = min(bisect_right(self._measure_ends, time), len(self._measure_ends) - 1)
        offset = (time - self._measure_ends[index]) % 1
        return time - offset, offset
