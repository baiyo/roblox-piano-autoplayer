#stellovate

from __future__ import annotations

from fractions import Fraction

from roblox_piano.recognition.geometry import Box
from roblox_piano.recognition.notation import Event, NoteHead, StemDirection
from roblox_piano.recognition.rhythm import MeasureTimer, MeasureTiming

EIGHTH = Fraction(1, 2)
SIXTEENTH = Fraction(1, 4)
THIRTY_SECOND = Fraction(1, 8)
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


def run(first_x: float, count: int, duration: Fraction, staff: int, beam: int) -> list[Event]:
    return [note(first_x + index * STEP, duration, staff, beam) for index in range(count)]


def solve(events: list[Event], meter: int) -> MeasureTiming:
    ordered = sorted(events, key=lambda event: event.x)
    return MeasureTimer(ordered, [], Fraction(meter), 1.0, may_be_short=False).solve()


def starts_of(timing: MeasureTiming, events: list[Event]) -> list[Fraction]:
    return [timing.starts[id(event)] for event in events]


def test_bar_of_unmarked_sextuplets_fits_its_time_signature() -> None:
    down = StemDirection.DOWN
    lower = [note(index * STEP, SIXTEENTH, 1, index // 6, down) for index in range(24)]
    lower[18] = rest(18 * STEP, SIXTEENTH, 1)
    eighths = [note(2 * index * STEP, EIGHTH, 0, 4 + index // 3, down) for index in range(6)]
    quarters = [note(4 * index * STEP, Fraction(1)) for index in range(3)]
    melody = [note((12 + 2 * index) * STEP, EIGHTH, 0, 6 + index // 3) for index in range(6)]
    echo = [note((12 + index) * STEP, SIXTEENTH, 0, 8 + index // 2, down) for index in range(12)]

    timing = solve([*lower, *eighths, *quarters, *melody, *echo], 4)

    assert (timing.length, timing.warnings) == (4, ())
    assert starts_of(timing, lower) == [Fraction(index, 6) for index in range(24)]
    assert starts_of(timing, quarters) == [0, Fraction(2, 3), Fraction(4, 3)]


def test_free_run_is_spread_evenly_under_a_held_note() -> None:
    down = StemDirection.DOWN
    opening = [rest(0.0, SIXTEENTH)] + [
        note(index * STEP, SIXTEENTH, 0, index // 6, down) for index in range(1, 12)
    ]
    held = note(12 * STEP - 1.5, Fraction(2))
    lone = (6, 12, 18)
    free = [
        note(
            (12 + index) * STEP,
            SIXTEENTH,
            int(index % 6 > 2 or index in lone),
            None if index in lone else 2 + index // 7,
        )
        for index in range(19)
    ]
    bass = [note(x * STEP - 0.1, Fraction(1), 1, stem=down) for x in (0, 6, 11.5)]

    timing = solve([*opening, held, *free, *bass], 4)

    assert (timing.length, timing.warnings) == (4, ())
    assert starts_of(timing, [*bass, held]) == [0, 1, 2, 2]
    assert starts_of(timing, free) == [2 + Fraction(2 * index, 19) for index in range(19)]


def test_opening_note_starts_with_the_rest_beside_it() -> None:
    down = StemDirection.DOWN
    trill = note(1.3, Fraction(3, 2), stem=down)
    turn = [note(17.6 + 2.25 * index, THIRTY_SECOND, 0, index // 4) for index in range(12)]
    doubled = [note(26.7, SIXTEENTH, stem=down), note(35.7, SIXTEENTH, stem=down)]
    lower = [
        rest(0.0, EIGHTH, 1),
        rest(5.2, EIGHTH, 1),
        note(10.0, EIGHTH, 1),
        note(17.6, EIGHTH, 1),
        note(35.6, EIGHTH, 1),
    ]

    timing = solve([trill, *turn, *doubled, *lower], 3)

    assert (timing.length, timing.warnings) == (3, ())
    assert starts_of(timing, [trill, turn[0], *doubled]) == [0, Fraction(3, 2), 2, Fraction(5, 2)]
    assert starts_of(timing, lower) == [0, EIGHTH, 1, Fraction(3, 2), Fraction(5, 2)]


def test_bar_that_both_staves_print_short_is_not_reported() -> None:
    upper = [note(0.0, EIGHTH), note(STEP, EIGHTH)]
    lower = [note(0.0, Fraction(1), 1)]

    timing = solve([*upper, *lower], 4)

    assert (timing.length, timing.warnings) == (1, ())


def test_rests_show_that_a_run_of_three_is_a_triplet() -> None:
    down = StemDirection.DOWN
    rests = [rest(0.0, EIGHTH), rest(16.7, EIGHTH)]
    held = note(16.8, Fraction(3, 2), 1, stem=down)
    lower_run = [note(16.7 + 2.3 * index, SIXTEENTH, 1, 0) for index in range(3)]
    upper_run = [note(24.2 + 1.8 * index, THIRTY_SECOND, 0, 1) for index in range(3)]
    chord = note(24.2, SIXTEENTH, 1)
    ending = [
        note(x, duration, staff, stem=down)
        for x, duration in ((31.0, Fraction(1)), (35.0, EIGHTH), (38.4, Fraction(1)))
        for staff in (0, 1)
    ]

    timing = solve([*rests, held, *lower_run, *upper_run, chord, *ending], 3)

    assert starts_of(timing, lower_run) == [EIGHTH, Fraction(2, 3), Fraction(5, 6)]
    assert timing.starts[id(chord)] == timing.starts[id(upper_run[0])] == 1
    assert timing.starts[id(ending[0])] == Fraction(5, 4)
