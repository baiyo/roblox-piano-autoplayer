#stellovate

from __future__ import annotations

from fractions import Fraction

import pytest

from roblox_piano.recognition.cadenza import release_cadenza
from roblox_piano.recognition.geometry import Box
from roblox_piano.recognition.notation import Event, NoteHead
from roblox_piano.recognition.rhythm import MeasureTimer

THIRTY_SECOND = Fraction(1, 8)


def make_note(x: float, duration: Fraction, is_grace: bool = False) -> Event:
    head = NoteHead(Box(x, 0.0, x + 1.0, 1.0), 0, 0, duration, is_grace)
    return Event(x, 0, duration, (head,), is_grace=is_grace)


@pytest.mark.parametrize(
    ("small_notes", "main_x", "is_free"),
    [
        (12, None, True),
        (12, 15.0, True),
        (12, 0.0, True),
        (12, -5.0, True),
        (12, 40.0, False),
        (4, None, False),
        (4, -5.0, False),
    ],
)
def test_long_runs_get_their_own_time_unless_they_lead_to_a_main_note(
    small_notes: int,
    main_x: float | None,
    is_free: bool,
) -> None:
    events = [make_note(index * 3.0, THIRTY_SECOND, True) for index in range(small_notes)]
    if main_x is not None:
        events.append(make_note(main_x, Fraction(1)))

    assert release_cadenza(events, 1.0) is is_free
    assert events[0].is_grace is not is_free
    assert events[0].heads[0].is_grace is not is_free


def test_cadenza_lasts_as_long_as_its_notes() -> None:
    events = [make_note(index * 3.0, THIRTY_SECOND, True) for index in range(40)]
    is_free = release_cadenza(events, 1.0)

    timing = MeasureTimer(events, [], Fraction(4), 1.0, False, is_free).solve()

    assert timing.length == 5
    assert timing.warnings == ()
    assert [timing.starts[id(event)] for event in events] == [
        index * THIRTY_SECOND for index in range(40)
    ]
