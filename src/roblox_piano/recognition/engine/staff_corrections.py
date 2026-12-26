#stellovate

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction
from typing import Any

from roblox_piano.recognition.engine.false_graces import find_false_graces
from roblox_piano.recognition.engine.missed_ties import find_missed_ties
from roblox_piano.recognition.engine.note_lengths import find_wrong_lengths
from roblox_piano.recognition.engine.placed_notes import Token, TokenGroup, place_notes
from roblox_piano.recognition.engine.staff_picture import StaffPicture

CHORD = "chord"
QUARTER_NOTE = "note_4"


def correct_lengths(groups: Sequence[TokenGroup], picture: StaffPicture) -> None:
    notes = place_notes(groups, picture)
    for note, pattern in find_wrong_lengths(groups, notes, measure_ends(groups), picture):
        note.token.rhythm = QUARTER_NOTE if pattern is None else pattern.token.rhythm


def missed_ties(groups: Sequence[TokenGroup], picture: StaffPicture) -> list[tuple[Token, Token]]:
    notes = place_notes(groups, picture)
    return [
        (first.token, second.token)
        for first, second in find_missed_ties(notes, measure_ends(groups), picture)
    ]


def without_false_graces(
    tokens: Sequence[Any],
    groups: Sequence[TokenGroup],
    picture: StaffPicture,
) -> list[Any]:
    kept = list(tokens)
    for note in find_false_graces(place_notes(groups, picture)):
        index = next(index for index, token in enumerate(kept) if token is note.token)
        if index > 0 and kept[index - 1].rhythm == CHORD:
            del kept[index - 1 : index + 1]
        elif index + 1 < len(kept) and kept[index + 1].rhythm == CHORD:
            del kept[index : index + 2]
        else:
            del kept[index]
    return kept


def measure_ends(groups: Sequence[TokenGroup]) -> list[Fraction]:
    ends = [Fraction(0)] * (max((group.measure for group in groups), default=0) + 1)
    for group in groups:
        if not group.ends_measure:
            last = max((group.start + length for length in group.lengths), default=group.start)
            ends[group.measure] = max(ends[group.measure], last)
    return ends
