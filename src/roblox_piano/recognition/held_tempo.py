#stellovate

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Collection, Iterable, Sequence
from fractions import Fraction

from roblox_piano.recognition.notation import MarkKind
from roblox_piano.recognition.written_line import TimedMark
from roblox_piano.score.model import TempoChange

FERMATA_STRETCH = 1.75
PAUSE_SECONDS = 0.6
PAUSE_BEATS = Fraction(1, 8)
BEAT_RESOLUTION = 960

Span = tuple[Fraction, Fraction]


def bpm_at(changes: Sequence[TempoChange], beat: float) -> float:
    index = bisect_right(changes, beat, key=lambda change: change.start_beat) - 1
    return changes[max(index, 0)].quarter_bpm


def to_beats(seconds: float, bpm: float) -> Fraction:
    return Fraction(round(seconds * bpm / 60 * BEAT_RESOLUTION), BEAT_RESOLUTION)


def held_spans(
    marks: Iterable[TimedMark],
    onsets: Collection[Fraction],
    measure_ends: Sequence[Fraction],
) -> list[Span]:
    """A fermata holds its beat until the next note starts, or until the barline."""
    spans: list[Span] = []
    for time in sorted({time for time, mark in marks if mark.kind is MarkKind.HOLD}):
        measure_end = next((end for end in measure_ends if end > time), time)
        following = min((onset for onset in onsets if onset > time), default=measure_end)
        end = min(following, measure_end)
        if end > time:
            spans.append((time, end))
    return spans


def pause_times(marks: Iterable[TimedMark]) -> list[Fraction]:
    return sorted({time for time, mark in marks if mark.kind is MarkKind.PAUSE and time > 0})


def with_holds(changes: Sequence[TempoChange], spans: Iterable[Span]) -> list[TempoChange]:
    held = list(changes)
    for start, end in spans:
        inside = [
            TempoChange(change.start_beat, change.quarter_bpm / FERMATA_STRETCH)
            for change in held
            if start < change.start_beat < end
        ]
        opening = TempoChange(float(start), bpm_at(held, float(start)) / FERMATA_STRETCH)
        held = _with_span_replaced(held, start, end, [opening, *inside])
    return held


def with_pauses(changes: Sequence[TempoChange], times: Iterable[Fraction]) -> list[TempoChange]:
    """A pause is a silent sliver of a beat that is played very slowly."""
    paused = list(changes)
    slow = float(PAUSE_BEATS) * 60 / PAUSE_SECONDS
    for time in times:
        start = max(time - PAUSE_BEATS, Fraction(0))
        paused = _with_span_replaced(paused, start, time, [TempoChange(float(start), slow)])
    return paused


def _with_span_replaced(
    changes: Sequence[TempoChange],
    start: Fraction,
    end: Fraction,
    replacement: Sequence[TempoChange],
) -> list[TempoChange]:
    closing = TempoChange(float(end), bpm_at(changes, float(end)))
    outside = [change for change in changes if not float(start) <= change.start_beat <= float(end)]
    return sorted([*outside, *replacement, closing])
