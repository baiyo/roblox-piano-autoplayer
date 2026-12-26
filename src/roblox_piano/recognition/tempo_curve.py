#stellovate

from __future__ import annotations

from collections.abc import Mapping, Sequence
from fractions import Fraction

from roblox_piano.recognition.notation import MarkKind
from roblox_piano.recognition.written_line import TimedMark, WrittenBar, WrittenLine
from roblox_piano.score.model import TempoChange

DEFAULT_BPM = 120.0
FINAL_SLOWDOWN = 0.7
FINAL_SPEEDUP = 1.25
LONGEST_TEMPO_RAMP = Fraction(8)
RAMP_STEP = Fraction(1, 2)
TEMPO_KINDS = frozenset(
    {
        MarkKind.TEMPO,
        MarkKind.SLOW_DOWN,
        MarkKind.SPEED_UP,
        MarkKind.RESTORE,
        MarkKind.FIRST_TEMPO,
    }
)


def find_opening_bpm(order: Sequence[int], bars: Sequence[WrittenBar]) -> float | None:
    for bar in order:
        for _, mark in sorted(bars[bar].marks, key=lambda item: item[0]):
            if mark.kind is MarkKind.TEMPO and mark.quarter_bpm is not None:
                return mark.quarter_bpm
    return None


def played_tempo(
    order: Sequence[int],
    bars: Sequence[WrittenBar],
    lines: Mapping[int, WrittenLine],
    opening_bpm: float,
) -> list[TempoChange]:
    curves = {line: _line_changes(line, opening_bpm) for line in set(lines.values())}
    played: dict[Fraction, float] = {}
    time = Fraction(0)
    for bar in order:
        line = lines[bar]
        start = line.starts[bar]
        end = start + bars[bar].length
        for change_time, bpm in curves[line]:
            if change_time <= start:
                played[time] = bpm
            elif change_time < end:
                played[time + change_time - start] = bpm
        time += bars[bar].length
    changes: list[TempoChange] = []
    for change_time, bpm in sorted(played.items()):
        if not changes or changes[-1].quarter_bpm != bpm:
            changes.append(TempoChange(float(change_time), bpm))
    return changes


def _line_changes(line: WrittenLine, opening_bpm: float) -> list[tuple[Fraction, float]]:
    ordered = sorted(
        (item for item in line.marks if item[1].kind in TEMPO_KINDS),
        key=lambda item: (item[0], item[1].kind is not MarkKind.RESTORE),
    )
    changes = {Fraction(0): opening_bpm}
    steady_bpm = current = opening_bpm
    for index, (time, mark) in enumerate(ordered):
        if mark.kind is MarkKind.TEMPO and mark.quarter_bpm is not None:
            steady_bpm = current = mark.quarter_bpm
            changes[time] = current
        elif mark.kind is MarkKind.FIRST_TEMPO:
            steady_bpm = current = opening_bpm
            changes[time] = current
        elif mark.kind is MarkKind.RESTORE:
            current = steady_bpm
            changes[time] = current
        else:
            following = _next_time(ordered[index + 1 :], time, line.end)
            target = current * (
                FINAL_SLOWDOWN if mark.kind is MarkKind.SLOW_DOWN else FINAL_SPEEDUP
            )
            span = min(following - time, LONGEST_TEMPO_RAMP)
            steps = max(int(span / RAMP_STEP), 1)
            for step in range(steps):
                ratio = (step + 1) / steps
                changes[time + step * RAMP_STEP] = round(current + (target - current) * ratio, 3)
            current = target
    return sorted(changes.items())


def _next_time(following: Sequence[TimedMark], time: Fraction, end: Fraction) -> Fraction:
    return next((later for later, _ in following if later > time), end)
