#stellovate

from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction

import pytest

from roblox_piano.recognition.engine.placed_notes import TokenGroup
from roblox_piano.recognition.engine.staff_corrections import (
    correct_lengths,
    missed_ties,
    without_false_graces,
)
from roblox_piano.recognition.engine.staff_picture import (
    StaffLines,
    StaffPicture,
    steps_below_top_line,
)
from roblox_piano.recognition.engine.uncertain_signs import (
    SignChances,
    average_chances,
    choose_missed_signs,
    is_any_sign_uncertain,
)

SPACE = 8
TOP = 40
WIDTH, HEIGHT = 240, 130
BLACK, FADED = 0, 180
EIGHTH, QUARTER, HALF = Fraction(1, 8), Fraction(1, 4), Fraction(1, 2)
LENGTHS = {
    "note_8": EIGHTH,
    "note_4": QUARTER,
    "note_2": HALF,
    "note_4.": Fraction(3, 8),
    "note_2.": Fraction(3, 4),
    "note_8G": Fraction(0),
}


@dataclass(eq=False)
class FakeToken:
    rhythm: str
    pitch: str = "."
    position: str = "upper"
    lift: str = "_"
    slur: str = "_"
    coordinates: tuple[float, float] | None = None


@dataclass
class Drawing:
    rows: list[list[int]] = field(default_factory=lambda: [[255] * WIDTH for _ in range(HEIGHT)])

    def __post_init__(self) -> None:
        for line in range(5):
            self.box(0, WIDTH, TOP + line * SPACE, TOP + line * SPACE + 1)

    def box(self, left: int, right: int, top: int, bottom: int, shade: int = BLACK) -> None:
        for y in range(top, bottom):
            for x in range(left, right):
                self.rows[y][x] = shade

    def head(self, x: int, pitch: str) -> None:
        middle = height(pitch)
        for y in range(HEIGHT):
            for dx in range(-5, 6):
                if (dx / 5.5) ** 2 + ((y - middle) / 4) ** 2 <= 1:
                    self.rows[y][x + dx] = BLACK

    def curve(self, left: int, right: int, y: float, bow: float) -> None:
        for x in range(left, right + 1):
            way = (x - left) / (right - left)
            middle = round(y + bow * 4 * way * (1 - way))
            self.box(x, x + 1, middle, middle + 2)

    def picture(self) -> StaffPicture:
        lines = StaffLines(0, tuple(TOP + line * SPACE for line in range(5)))
        return StaffPicture(self.rows, [[lines]], dark_below=150, marked_below=200)


def height(pitch: str) -> float:
    return TOP + steps_below_top_line(pitch, "clef_G2") * SPACE / 2


def note(x: int, pitch: str, rhythm: str, position: str = "upper", slur: str = "_") -> FakeToken:
    return FakeToken(rhythm, pitch, position, slur=slur, coordinates=(x, 0))


def group(start: Fraction, *tokens: FakeToken, measure: int = 0) -> TokenGroup:
    lengths = tuple(LENGTHS[token.rhythm] for token in tokens)
    return TokenGroup(tokens, start, lengths, measure, ends_measure=False)


@pytest.mark.parametrize(
    ("pitch", "clef", "steps"),
    [("F5", "clef_G2", 0), ("C4", "clef_G2", 10), ("A3", "clef_F4", 0), ("C4", "clef_C3", 4)],
)
def test_knows_the_line_of_a_pitch(pitch: str, clef: str, steps: int) -> None:
    assert steps_below_top_line(pitch, clef) == steps


@pytest.mark.parametrize(
    ("curve_bow", "slur", "is_tied"),
    [(5, "_", True), (None, "_", False), (None, "slurStart", False), (5, "slurStart", True)],
)
def test_ties_equal_notes_of_two_voices_only_when_a_curve_is_drawn(
    curve_bow: int | None,
    slur: str,
    is_tied: bool,
) -> None:
    drawing = Drawing()
    drawing.head(60, "D4")
    drawing.head(110, "D4")
    if curve_bow is not None:
        drawing.curve(65, 105, height("D4") + 4, curve_bow)
    first, second = note(60, "D4", "note_8", slur=slur), note(110, "D4", "note_8", "upper2")
    groups = [group(QUARTER, first), group(QUARTER + EIGHTH, second)]
    ties = missed_ties(groups, drawing.picture())
    assert ties == ([(first, second)] if is_tied else [])


def test_a_curve_to_another_pitch_is_no_tie() -> None:
    drawing = Drawing()
    for x, pitch in ((60, "D4"), (110, "D4"), (160, "D4")):
        drawing.head(x, pitch)
    drawing.curve(65, 105, height("D4") + 4, 5)
    tokens = [note(x, "D4", "note_8") for x in (60, 110, 160)]
    groups = [group(index * EIGHTH, token) for index, token in enumerate(tokens)]
    assert missed_ties(groups, drawing.picture()) == [(tokens[0], tokens[1])]


def test_a_beam_or_staff_line_between_equal_notes_is_no_tie() -> None:
    drawing = Drawing()
    drawing.head(60, "B4")
    drawing.head(110, "B4")
    drawing.box(56, 107, 80, 85)
    drawing.box(65, 105, 60, 64)
    first, second = note(60, "B4", "note_8"), note(110, "B4", "note_8")
    groups = [group(Fraction(0), first), group(EIGHTH, second)]
    assert missed_ties(groups, drawing.picture()) == []


@pytest.mark.parametrize(
    ("stem_bottom", "shade", "expected"),
    [(104, BLACK, "note_4"), (104, FADED, "note_4"), (96, BLACK, "note_8")],
)
def test_a_stem_through_the_beam_holds_the_lower_note(
    stem_bottom: int,
    shade: int,
    expected: str,
) -> None:
    drawing = Drawing()
    drawing.head(60, "E4")
    drawing.head(160, "G4")
    drawing.head(160, "E4")
    drawing.head(200, "F4")
    drawing.box(155, 157, 72, stem_bottom, shade)
    drawing.box(130, 197, 92, 96)
    held, upper = note(160, "E4", "note_8"), note(160, "G4", "note_8")
    groups = [
        group(Fraction(0), note(60, "E4", "note_2.", "upper2"), note(60, "C5", "note_2.")),
        group(Fraction(3, 4), upper, held),
        group(Fraction(7, 8), note(200, "F4", "note_8")),
    ]
    correct_lengths(groups, drawing.picture())
    assert (held.rhythm, upper.rhythm) == (expected, "note_8")


@pytest.mark.parametrize(("has_own_stem", "expected"), [(False, "note_8"), (True, "note_4")])
def test_notes_on_one_stem_get_one_length(has_own_stem: bool, expected: str) -> None:
    drawing = Drawing()
    for pitch in ("A4", "E4", "C4"):
        drawing.head(100, pitch)
    if has_own_stem:
        drawing.box(95, 97, 80, 104)
    lowest = note(100, "C4", "note_4")
    chord = group(Fraction(5, 8), note(100, "A4", "note_8"), note(100, "E4", "note_8"), lowest)
    correct_lengths([chord], drawing.picture())
    assert lowest.rhythm == expected


@pytest.mark.parametrize("has_head", [True, False])
def test_drops_grace_notes_without_a_head(has_head: bool) -> None:
    drawing = Drawing()
    if has_head:
        drawing.head(60, "D4")
    grace, main = note(60, "D4", "note_8G"), note(90, "E4", "note_4")
    groups = [group(Fraction(0), grace), group(Fraction(0), main)]
    kept = without_false_graces([grace, main], groups, drawing.picture())
    assert kept == ([grace, main] if has_head else [main])


def test_drops_a_false_grace_from_inside_a_chord() -> None:
    grace, main = note(60, "D4", "note_8G"), note(60, "E4", "note_4")
    tokens = [grace, FakeToken("chord"), main]
    groups = [group(Fraction(0), grace, main)]
    assert without_false_graces(tokens, groups, Drawing().picture()) == [main]


def test_adds_only_the_clearest_hinted_sign_of_a_chord() -> None:
    sharp, neighbour = note(60, "F4", "note_4"), note(60, "A4", "note_4")
    looks = [{"_": 0.8, "#": 0.2}, {"_": 0.4, "#": 0.6}]
    chord = [
        SignChances(sharp, average_chances(looks)),
        SignChances(neighbour, {"_": 0.68, "b": 0.32}),
    ]
    assert is_any_sign_uncertain(chord)
    assert choose_missed_signs([chord]) == [(sharp, "#")]


def test_leaves_clear_notes_and_read_signs_alone() -> None:
    clear, read = note(60, "F4", "note_4"), note(90, "A4", "note_4")
    read.lift = "b"
    notes = [SignChances(clear, {"_": 0.96, "#": 0.04}), SignChances(read, {"b": 0.6, "#": 0.4})]
    assert not is_any_sign_uncertain(notes)
    assert choose_missed_signs([notes]) == []
