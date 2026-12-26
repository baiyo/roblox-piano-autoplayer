#stellovate

from __future__ import annotations

from fractions import Fraction

from roblox_piano.recognition.geometry import Box
from roblox_piano.recognition.notation import Event, NoteHead, StemDirection
from roblox_piano.recognition.rhythm import MeasureTimer, MeasureTiming

EIGHTH = Fraction(1, 2)
SIXTEENTH = Fraction(1, 4)
STEP = 3.0


def note(
    x: float,
    duration: Fraction,
    staff: int = 0,
    beam: int | None = None,
    stem: StemDirection = StemDirection.UP,
) -> Event:
    head = NoteHead(Box(x, 0.0, x + 1.0, 1.0), staff, 0, duration, False)
    return Event(x, staff, duration, (head,), stem, frozenset() if beam is None else frozenset({beam}))


def rest(x: float, duration: Fraction, staff: int = 0) -> Event:
    return Event(x, staff, duration)


def solve(events: list[Event], meter: int, may_be_short: bool = False) -> MeasureTiming:
    ordered = sorted(events, key=lambda event: event.x)
    return MeasureTimer(ordered, [], Fraction(meter), 1.0, may_be_short).solve()


def starts_of(timing: MeasureTiming, events: list[Event]) -> list[Fraction]:
    return [timing.starts[id(event)] for event in events]


def arpeggio(first_x: float, beam: int, skipped: int | None = None) -> list[Event]:
    staves = [1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1]
    return [
        rest(first_x + index * STEP, SIXTEENTH, staff)
        if index == skipped
        else note(first_x + index * STEP, SIXTEENTH, staff, beam)
        for index, staff in enumerate(staves)
    ]


def test_fourteen_notes_across_two_staves_fill_half_a_bar() -> None:
    first, second = arpeggio(0.0, 0), arpeggio(14 * STEP, 1)

    timing = solve([*first, *second], 4, may_be_short=True)

    assert timing.length == 4
    assert starts_of(timing, first) == [Fraction(index, 7) for index in range(14)]
    assert starts_of(timing, second) == [2 + Fraction(index, 7) for index in range(14)]


def test_rest_inside_a_beam_keeps_its_place_under_the_melody() -> None:
    first, second = arpeggio(0.0, 0, skipped=7), arpeggio(14 * STEP, 1, skipped=7)
    melody = [
        rest(0.0, Fraction(1), 2),
        note(7 * STEP, EIGHTH, 2),
        rest(10 * STEP, EIGHTH, 2),
        note(14 * STEP, EIGHTH, 2),
        rest(17 * STEP, EIGHTH, 2),
        note(21 * STEP, EIGHTH, 2),
        rest(24 * STEP, EIGHTH, 2),
    ]

    timing = solve([*first, *second, *melody], 4)

    assert timing.warnings == ()
    assert starts_of(timing, melody[1::2]) == [1, 2, 3]
    assert timing.starts[id(first[8])] == Fraction(8, 7)


def test_unmarked_triplets_end_with_a_rest() -> None:
    upper = [
        event
        for beat in range(4)
        for event in (
            note(beat * 9.0, EIGHTH, beam=beat),
            note(beat * 9.0 + 3, EIGHTH, beam=beat),
            rest(beat * 9.0 + 6, EIGHTH),
        )
    ]
    lower = [note(beat * 9.0, Fraction(1), 1) for beat in range(4)]

    timing = solve([*upper, *lower], 4)

    assert timing.warnings == ()
    assert starts_of(timing, upper) == [Fraction(index, 3) for index in range(12)]


def test_beam_that_changes_sides_is_still_one_run() -> None:
    down = StemDirection.DOWN
    opening = [note(index * STEP, SIXTEENTH, beam=0) for index in (0, 1, 4, 5)]
    middle = [note(index * STEP, SIXTEENTH, beam=1, stem=down) for index in (2, 3)]
    later = [note((6 + index) * STEP, SIXTEENTH, beam=2) for index in range(6)]

    timing = solve([*opening, *middle, *later], 2)

    assert timing.warnings == ()
    assert starts_of(timing, [*opening[:2], *middle, *opening[2:]]) == [
        Fraction(index, 6) for index in range(6)
    ]
    assert starts_of(timing, later) == [1 + Fraction(index, 6) for index in range(6)]


def test_written_out_bar_keeps_its_plain_lengths() -> None:
    events = [note(index * STEP, SIXTEENTH, beam=index // 4) for index in range(16)]

    timing = solve(events, 4)

    assert starts_of(timing, events) == [Fraction(index, 4) for index in range(16)]


def test_run_that_does_not_fill_the_bar_is_reported() -> None:
    events = [note(0.0, Fraction(4), stem=StemDirection.NONE), note(1.2, Fraction(6), 1)]

    timing = solve(events, 4)

    assert timing.length != 4
    assert any("time signature" in warning for warning in timing.warnings)


def test_run_with_a_guessed_start_is_reported() -> None:
    down = StemDirection.DOWN
    events = [
        note(0.0, Fraction(3, 2), stem=down),
        note(4.6, EIGHTH, stem=down),
        note(7.1, Fraction(3, 4), beam=2, stem=down),
        note(10.2, Fraction(3, 4), beam=2, stem=down),
        note(11.2, Fraction(1), 1, stem=down),
        note(13.3, EIGHTH, beam=2, stem=down),
    ]

    assert any("best guess" in warning for warning in solve(events, 6).warnings)


def test_run_shared_by_two_staves_is_not_reported_when_one_staff_stops_early() -> None:
    staves = (0, 1, 1, 0, 1, 0)
    events = [
        note((2 * pair + index) * STEP, SIXTEENTH, staff, pair)
        for pair, staff in enumerate(staves)
        for index in range(2)
    ]

    timing = solve(events, 3)

    assert starts_of(timing, events) == [Fraction(index, 4) for index in range(12)]
    assert timing.warnings == ()
