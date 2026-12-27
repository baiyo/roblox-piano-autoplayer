#stellovate

from __future__ import annotations

import re
from bisect import bisect_right
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction

from roblox_piano.recognition.notation import Mark, MarkKind, NoteHead
from roblox_piano.recognition.written_line import TimedMark, WrittenLine
from roblox_piano.score.model import DEFAULT_LOUDNESS

LOUDEST = 126
QUIETEST = 16
LOUDNESS_STEP = 16
ACCENT_BOOST = 16
MARCATO_BOOST = 24
SOFT_PEDAL_DROP = 16
TARGET_REACH = Fraction(4)
CONTINUATION_REACH = Fraction(1, 2)
TEXT_CHANGE_REACH = Fraction(32)
TEXT_CHANGE_LENGTH = Fraction(8)
DIRECTIONS = {
    MarkKind.LOUDER: 1,
    MarkKind.LOUDER_TEXT: 1,
    MarkKind.SOFTER: -1,
    MarkKind.SOFTER_TEXT: -1,
}
TEXT_KINDS = frozenset({MarkKind.LOUDER_TEXT, MarkKind.SOFTER_TEXT})
DYNAMIC_LOUDNESS = {
    "ppp": 16,
    "pp": 33,
    "p": 49,
    "mp": 64,
    "mf": 80,
    "f": 96,
    "ff": 112,
    "fff": 126,
}
STRONG_ACCENTS = {
    "sf": 112,
    "sfz": 112,
    "fz": 112,
    "sffz": 126,
    "sfffz": 126,
    "rf": 112,
    "rfz": 112,
    "fp": 96,
    "sfp": 112,
    "sfpp": 112,
}
LEVEL_AFTER_ACCENT = {"fp": "p", "sfp": "p", "sfpp": "pp"}
BEYOND_THE_SCALE = re.compile(r"^(p{4,}|f{4,}|n)$")
MARK_ORDER = {
    MarkKind.LOUDNESS_CHANGE_END: 0,
    MarkKind.DYNAMIC: 1,
}


def dynamic_marks(text: str) -> list[tuple[MarkKind, int]]:
    if BEYOND_THE_SCALE.match(text):
        return [(MarkKind.DYNAMIC, LOUDEST if text[0] == "f" else QUIETEST)]
    if text in DYNAMIC_LOUDNESS:
        return [(MarkKind.DYNAMIC, DYNAMIC_LOUDNESS[text])]
    if text not in STRONG_ACCENTS:
        return []
    accent = (MarkKind.STRONG_ACCENT, STRONG_ACCENTS[text])
    if text in LEVEL_AFTER_ACCENT:
        return [accent, (MarkKind.DYNAMIC, DYNAMIC_LOUDNESS[LEVEL_AFTER_ACCENT[text]])]
    return [accent]


@dataclass(frozen=True)
class LoudnessChange:
    start: Fraction
    end: Fraction
    before: int
    after: int


class LoudnessCurve:
    def __init__(self, marks: Sequence[TimedMark], staff: int) -> None:
        own = [item for item in marks if item[1].staff in (None, staff)]
        self._accents = {
            time: mark.loudness
            for time, mark in own
            if mark.kind is MarkKind.STRONG_ACCENT and mark.loudness is not None
        }
        self._soft_pedal = sorted(
            (time, mark.kind is MarkKind.SOFT_PEDAL_DOWN)
            for time, mark in own
            if mark.kind in (MarkKind.SOFT_PEDAL_DOWN, MarkKind.SOFT_PEDAL_UP)
        )
        shaping = [
            item for item in own if item[1].kind in DIRECTIONS or item[1].kind in MARK_ORDER
        ]
        shaping.sort(key=lambda item: (item[0], MARK_ORDER.get(item[1].kind, len(MARK_ORDER))))
        self._changes = self._find_changes(shaping)

    def level_at(self, time: Fraction, boost: int, is_grace: bool = False) -> int:
        """A strong accent such as sf is for the main note, not for the grace notes before it."""
        index = bisect_right(self._changes, time, key=lambda change: change.start) - 1
        level = float(DEFAULT_LOUDNESS)
        if index >= 0:
            change = self._changes[index]
            level = change.after
            if time < change.end:
                ratio = float((time - change.start) / (change.end - change.start))
                level = change.before + (change.after - change.before) * ratio
        accent = 0 if is_grace else self._accents.get(time, 0)
        level = max(level + boost, accent)
        if self._is_soft_pedal_down(time):
            level -= SOFT_PEDAL_DROP
        return round(min(max(level, QUIETEST), LOUDEST))

    def _is_soft_pedal_down(self, time: Fraction) -> bool:
        index = bisect_right(self._soft_pedal, time, key=lambda change: change[0]) - 1
        return index >= 0 and self._soft_pedal[index][1]

    def _find_changes(self, marks: Sequence[TimedMark]) -> list[LoudnessChange]:
        changes: list[LoudnessChange] = []
        level = DEFAULT_LOUDNESS
        for index, (time, mark) in enumerate(marks):
            if mark.kind is MarkKind.DYNAMIC and mark.loudness is not None:
                level = mark.loudness
                changes.append(LoudnessChange(time, time, level, level))
                continue
            is_overlapping = bool(changes) and time < changes[-1].end
            if mark.kind not in DIRECTIONS or is_overlapping:
                continue
            end = self._change_end(marks, index)
            if end > time:
                following = marks[index + 1 :]
                target = self._change_target(following, end, level, DIRECTIONS[mark.kind])
                changes.append(LoudnessChange(time, end, level, target))
                level = target
        return changes

    def _change_end(self, marks: Sequence[TimedMark], index: int) -> Fraction:
        start, mark = marks[index]
        if mark.kind in TEXT_KINDS:
            following = next(
                (
                    time
                    for time, other in marks[index + 1 :]
                    if time > start and other.kind is not MarkKind.LOUDNESS_CHANGE_END
                ),
                None,
            )
            if following is not None and following - start <= TEXT_CHANGE_REACH:
                return following
            return start + TEXT_CHANGE_LENGTH
        end = start
        for time, other in marks[index + 1 :]:
            if other.kind is MarkKind.LOUDNESS_CHANGE_END and time > end:
                end = time
                if not any(
                    0 <= later - time <= CONTINUATION_REACH and candidate.kind is mark.kind
                    for later, candidate in marks[index + 1 :]
                ):
                    break
            elif other.kind is MarkKind.DYNAMIC and time > start:
                return time
        return end

    def _change_target(
        self,
        following: Sequence[TimedMark],
        end: Fraction,
        level: int,
        direction: int,
    ) -> int:
        for time, mark in following:
            if time > end + TARGET_REACH:
                break
            if mark.kind is MarkKind.DYNAMIC and mark.loudness is not None and time >= end:
                if (mark.loudness - level) * direction > 0:
                    return mark.loudness
                break
        return min(max(level + direction * LOUDNESS_STEP, QUIETEST), LOUDEST)


class WrittenLoudness:
    def __init__(self, lines: Mapping[int, WrittenLine]) -> None:
        self._lines = lines
        self._curves: dict[tuple[WrittenLine, int], LoudnessCurve] = {}

    def level_at(self, bar: int, offset: Fraction, head: NoteHead) -> int:
        line = self._lines[bar]
        if (line, head.staff) not in self._curves:
            self._curves[line, head.staff] = LoudnessCurve(line.marks, head.staff)
        boost = MARCATO_BOOST if head.is_marcato else ACCENT_BOOST if head.is_accented else 0
        time = line.starts[bar] + offset
        return self._curves[line, head.staff].level_at(time, boost, head.is_grace)
