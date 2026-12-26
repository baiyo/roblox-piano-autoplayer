#stellovate

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Any, Protocol

from roblox_piano.recognition.engine.staff_picture import StaffPicture, steps_below_top_line

UPPER, LOWER = 0, 1
PITCHED_CLEFS = ("clef_G", "clef_F", "clef_C")
FIRST_CLEFS = ("clef_G2", "clef_F4")
GRACE_MARK = "G"


class Token(Protocol):
    """One symbol as the engine writes it down."""

    rhythm: str
    pitch: str
    lift: str
    slur: str
    position: str
    coordinates: Any


@dataclass(frozen=True)
class TokenGroup:
    """Symbols which start together, with their time in the measure in whole notes."""

    tokens: tuple[Token, ...]
    start: Fraction
    lengths: tuple[Fraction, ...]
    measure: int
    ends_measure: bool


@dataclass(frozen=True)
class PlacedNote:
    """One note of the engine with its time and the place of its head in the picture."""

    token: Token
    measure: int
    start: Fraction
    length: Fraction
    staff: int
    x: float
    y: float
    head_ink: float

    @property
    def end(self) -> Fraction:
        return self.start + self.length

    @property
    def is_grace(self) -> bool:
        return self.token.rhythm.endswith(GRACE_MARK)


def place_notes(groups: Sequence[TokenGroup], picture: StaffPicture) -> list[PlacedNote]:
    """Find the head of every note, because the engine only knows about where it looked."""
    clefs = list(FIRST_CLEFS)
    notes: list[PlacedNote] = []
    for group in groups:
        for token in group.tokens:
            if token.rhythm.startswith(PITCHED_CLEFS):
                clefs[_staff_of(token)] = token.rhythm
        if group.ends_measure:
            continue
        for token, length in zip(group.tokens, group.lengths, strict=True):
            if not is_pitched(token) or token.coordinates is None:
                continue
            staff = min(_staff_of(token), picture.staff_count - 1)
            rough_x = _middle_x(group.tokens)
            y = picture.height_of(staff, rough_x, steps_below_top_line(token.pitch, clefs[staff]))
            x, ink = picture.find_head(rough_x, y)
            notes.append(PlacedNote(token, group.measure, group.start, length, staff, x, y, ink))
    return notes


def is_pitched(token: Token) -> bool:
    return token.rhythm.startswith("note") and token.pitch not in ("_", ".")


def _staff_of(token: Token) -> int:
    return LOWER if token.position.startswith("lower") else UPPER


def _middle_x(tokens: Sequence[Token]) -> float:
    places = sorted(
        float(token.coordinates[0]) for token in tokens if token.coordinates is not None
    )
    return places[len(places) // 2]
