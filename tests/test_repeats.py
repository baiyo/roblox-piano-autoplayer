#stellovate

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction

from roblox_piano.playback.tempo_map import TempoMap
from roblox_piano.recognition.geometry import Box
from roblox_piano.recognition.notation import (
    Mark,
    MarkKind,
    Measure,
    NavigationKind,
    NoteHead,
    PlacedHead,
)
from roblox_piano.recognition.performance import perform
from roblox_piano.score.model import Score

BAR_LENGTH = Fraction(4)


def _bar(
    *marks: Mark,
    starts_repeat: bool = False,
    ends_repeat: bool = False,
    passes: Sequence[int] = (),
    navigation: Sequence[NavigationKind] = (),
) -> Measure:
    head = NoteHead(Box(0, 0, 1, 1), 0, 0, BAR_LENGTH, False)
    return Measure(
        BAR_LENGTH,
        [PlacedHead(Fraction(0), BAR_LENGTH, 60, head)],
        [(Fraction(0), mark) for mark in marks],
        starts_repeat=starts_repeat,
        ends_repeat=ends_repeat,
        passes=frozenset(passes),
        navigation=frozenset(navigation),
    )


def _tempo(bpm: float) -> Mark:
    return Mark(0, MarkKind.TEMPO, bpm)


def _dynamic(loudness: int) -> Mark:
    return Mark(0, MarkKind.DYNAMIC, loudness=loudness)


def _bar_seconds(score: Score) -> list[float]:
    tempo = TempoMap(score.tempo_changes)
    return [
        round(tempo.seconds_at(start + 4) - tempo.seconds_at(start), 2)
        for start in score.measure_starts
    ]


def _loudness(score: Score) -> list[int]:
    return [note.loudness for note in score.notes]


def test_repeat_starts_at_the_speed_it_had_the_first_time() -> None:
    bars = [
        _bar(_tempo(120)),
        _bar(starts_repeat=True),
        _bar(Mark(0, MarkKind.SLOW_DOWN), ends_repeat=True),
    ]
    seconds = _bar_seconds(perform("song", bars, []))
    assert seconds[2] > seconds[1]
    assert seconds[3:] == seconds[1:3]


def test_repeat_starts_at_the_loudness_it_had_the_first_time() -> None:
    bars = [_bar(_dynamic(33)), _bar(starts_repeat=True), _bar(_dynamic(112), ends_repeat=True)]
    assert _loudness(perform("song", bars, [])) == [33, 33, 112, 33, 112]


def test_second_ending_ignores_marks_inside_the_first() -> None:
    bars = [
        _bar(_tempo(120), _dynamic(49)),
        _bar(_tempo(60), _dynamic(112), ends_repeat=True, passes=[1]),
        _bar(passes=[2]),
    ]
    score = perform("song", bars, [])
    assert _bar_seconds(score) == [2, 4, 2, 2]
    assert _loudness(score) == [49, 112, 49, 49]


def test_coda_carries_on_from_the_bar_that_leaves_for_it() -> None:
    bars = [
        _bar(_tempo(120), _dynamic(49), navigation=[NavigationKind.TO_CODA]),
        _bar(_tempo(60), _dynamic(112), navigation=[NavigationKind.DA_CAPO]),
        _bar(navigation=[NavigationKind.CODA]),
    ]
    score = perform("song", bars, [])
    assert _bar_seconds(score) == [2, 4, 2, 2]
    assert _loudness(score) == [49, 112, 49, 49]


def test_hairpin_that_ends_on_the_barline_is_kept_when_the_song_jumps_there() -> None:
    bars = [
        _bar(_dynamic(96), navigation=[NavigationKind.TO_CODA]),
        _bar(Mark(0, MarkKind.SOFTER), navigation=[NavigationKind.DA_CAPO]),
        _bar(Mark(0, MarkKind.LOUDNESS_CHANGE_END), navigation=[NavigationKind.CODA]),
    ]
    head = bars[1].heads[0].head
    bars[1].heads.append(PlacedHead(Fraction(2), Fraction(2), 62, head))
    assert _loudness(perform("song", bars, [])) == [96, 96, 88, 96, 96]


def test_repeat_is_swung_again_after_a_straight_ending() -> None:
    head = NoteHead(Box(0, 0, 1, 1), 0, 0, Fraction(1, 2), False)
    bars = [
        _bar(Mark(0, MarkKind.SWING)),
        _bar(starts_repeat=True),
        _bar(Mark(0, MarkKind.STRAIGHT), ends_repeat=True),
    ]
    bars[1].heads = [PlacedHead(Fraction(i, 2), Fraction(1, 2), 60 + i, head) for i in range(2)]
    starts = [note.start_beat for note in perform("song", bars, []).notes]
    assert [round(starts[index] % 4, 3) for index in (2, 5)] == [0.667, 0.667]


def test_note_doubled_on_both_staves_keeps_the_loudest_strike() -> None:
    bar = _bar(
        Mark(0, MarkKind.DYNAMIC, staff=0, loudness=33),
        Mark(0, MarkKind.DYNAMIC, staff=1, loudness=112),
    )
    lower = NoteHead(Box(0, 0, 1, 1), 1, 0, Fraction(1), False)
    bar.heads.append(PlacedHead(Fraction(0), Fraction(1), 60, lower))
    notes = perform("song", [bar], []).notes
    assert [(note.duration_beats, note.loudness) for note in notes] == [(4, 112)]
