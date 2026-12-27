#stellovate

from __future__ import annotations

from fractions import Fraction

import pytest

from roblox_piano.recognition.geometry import Box
from roblox_piano.recognition.measure_reader import MeasureReader
from roblox_piano.recognition.navigation_finder import interpret_navigation, join_words_and_signs
from roblox_piano.recognition.notation import (
    Barline,
    LongRest,
    Measure,
    NavigationKind,
    NavigationMark,
    SystemNotation,
)
from roblox_piano.recognition.playing_order import playing_order
from roblox_piano.recognition.text_marks import TextLine


def make_measures(count: int, marks: dict[int, NavigationKind]) -> list[Measure]:
    return [
        Measure(
            Fraction(4),
            navigation=frozenset({marks[index]} if index in marks else ()),
        )
        for index in range(count)
    ]


def test_dal_segno_al_coda_skips_to_the_coda() -> None:
    measures = make_measures(
        7,
        {
            1: NavigationKind.SEGNO,
            2: NavigationKind.TO_CODA,
            4: NavigationKind.DAL_SEGNO,
            5: NavigationKind.CODA,
        },
    )
    assert playing_order(measures) == [0, 1, 2, 3, 4, 1, 2, 5, 6]


def test_first_of_two_coda_signs_is_the_exit() -> None:
    measures = make_measures(
        6,
        {
            2: NavigationKind.CODA,
            3: NavigationKind.DA_CAPO,
            4: NavigationKind.CODA,
        },
    )
    assert playing_order(measures) == [0, 1, 2, 3, 0, 1, 4, 5]


def test_da_capo_stops_at_fine_and_takes_the_last_ending() -> None:
    measures = make_measures(5, {3: NavigationKind.FINE, 4: NavigationKind.DA_CAPO})
    measures[1].passes = frozenset({1})
    measures[1].ends_repeat = True
    measures[2].passes = frozenset({2})
    assert playing_order(measures) == [0, 1, 0, 2, 3, 4, 0, 2, 3]


def test_dal_segno_without_a_sign_is_ignored() -> None:
    assert playing_order(make_measures(3, {1: NavigationKind.DAL_SEGNO})) == [0, 1, 2]


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("D.S. al Coda", NavigationKind.DAL_SEGNO),
        ("Dosoalcoda", NavigationKind.DAL_SEGNO),
        ("D.C. al Fine", NavigationKind.DA_CAPO),
        ("D.C.", NavigationKind.DA_CAPO),
        ("?ocoda", NavigationKind.TO_CODA),
        ("Fine", NavigationKind.FINE),
        ("D?C", None),
        ("o", None),
        ("Dsus", None),
    ],
)
def test_navigation_words_are_understood(text: str, kind: NavigationKind | None) -> None:
    mark = interpret_navigation(TextLine(text, Box(0.0, 0.0, 1.0, 1.0)))
    assert (mark.kind if mark is not None else None) is kind


def test_sign_beside_words_is_not_a_second_mark() -> None:
    word = NavigationMark(NavigationKind.TO_CODA, Box(0.0, 0.0, 30.0, 8.0))
    beside = NavigationMark(NavigationKind.CODA, Box(35.0, -2.0, 45.0, 10.0))
    alone = NavigationMark(NavigationKind.CODA, Box(300.0, -2.0, 310.0, 10.0))
    assert join_words_and_signs([word], [beside, alone], 5.0) == [word, alone]


@pytest.mark.parametrize(
    ("endings", "order"),
    [
        ([{1}], [0, 1, 0, 2]),
        ([{1}, {2}], [0, 1, 0, 2, 3]),
        ([{1}, {2}, {3}], [0, 1, 0, 2, 0, 3, 4]),
        ([{1, 2}, {3}], [0, 1, 0, 1, 0, 2, 3]),
        ([{1, 3}, {2}], [0, 1, 0, 2, 0, 1, 3]),
        ([{1, 2}], [0, 1, 0, 1, 0, 2]),
    ],
)
def test_endings_that_all_close_with_a_repeat_sign(endings: list[set[int]], order: list[int]) -> None:
    measures = make_measures(len(endings) + 2, {})
    for measure, passes in zip(measures[1:], endings):
        measure.passes = frozenset(passes)
        measure.ends_repeat = True
    assert playing_order(measures) == order


def test_a_new_section_starts_after_an_ending_that_closes_with_a_repeat_sign() -> None:
    measures = make_measures(5, {})
    for index, passes in ((1, {1}), (2, {2})):
        measures[index].passes = frozenset(passes)
        measures[index].ends_repeat = True
    measures[3].ends_repeat = True
    assert playing_order(measures) == [0, 1, 0, 2, 3, 3, 4]


@pytest.mark.parametrize(
    ("kind", "bar"),
    [
        (NavigationKind.DA_CAPO, 4),
        (NavigationKind.TO_CODA, 4),
        (NavigationKind.FINE, 4),
        (NavigationKind.SEGNO, 0),
        (NavigationKind.CODA, 0),
    ],
)
def test_words_after_a_long_rest_wait_for_every_resting_bar(
    kind: NavigationKind, bar: int
) -> None:
    notation = SystemNotation(1, 5.0, 0.0, 200.0)
    notation.barlines = [Barline(200.0)]
    notation.long_rests = [LongRest(100.0, 5)]
    notation.navigation = [NavigationMark(kind, Box(5.0, 0.0, 35.0, 5.0))]
    reader = MeasureReader()
    reader.read_system(notation)
    marked = [index for index, item in enumerate(reader.measures) if kind in item.navigation]
    assert (len(reader.measures), marked) == (5, [bar])
