#stellovate

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction

from roblox_piano.recognition.notation import Mark, MarkKind
from roblox_piano.score.model import DEFAULT_LOUDNESS

LOUDEST = 126
QUIETEST = 16
LOUDNESS_STEP = 16
ACCENT_BOOST = 16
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
MARK_ORDER = {
    MarkKind.LOUDNESS_CHANGE_END: 0,
    MarkKind.DYNAMIC: 1,
}

TimedMark = tuple[Fraction, Mark]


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
        shaping = [
            item for item in own if item[1].kind in DIRECTIONS or item[1].kind in MARK_ORDER
        ]
        shaping.sort(key=lambda item: (item[0], MARK_ORDER.get(item[1].kind, len(MARK_ORDER))))
        self._changes = self._find_changes(shaping)

    def level_at(self, time: Fraction, is_accented: bool) -> int:
        index = bisect_right(self._changes, time, key=lambda change: change.start) - 1
        level = float(DEFAULT_LOUDNESS)
        if index >= 0:
            change = self._changes[index]
            level = change.after
            if time < change.end:
                ratio = float((time - change.start) / (change.end - change.start))
                level = change.before + (change.after - change.before) * ratio
        if is_accented:
            level += ACCENT_BOOST
        level = max(level, self._accents.get(time, 0))
        return round(min(max(level, QUIETEST), LOUDEST))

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
