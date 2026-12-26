#stellovate

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from roblox_piano.recognition.engine.placed_notes import Token, is_pitched

NO_SIGN = "_"
SIGNS = ("#", "b", "N")
SUSPICIOUS_CHANCE = 0.1
ACCEPTED_CHANCE = 0.3


@dataclass(frozen=True)
class SignChances:
    """How likely every sharp, flat or natural sign is in front of one note."""

    token: Token
    chances: Mapping[str, float]

    @property
    def best_sign(self) -> str:
        return max(SIGNS, key=lambda sign: self.chances.get(sign, 0.0))

    @property
    def best_chance(self) -> float:
        return self.chances.get(self.best_sign, 0.0)


def is_any_sign_uncertain(notes: Sequence[SignChances]) -> bool:
    return any(_is_open(note) and note.best_chance >= SUSPICIOUS_CHANCE for note in notes)


def choose_missed_signs(chords: Sequence[Sequence[SignChances]]) -> list[tuple[Token, str]]:
    """Pick signs which most looks at the staff hint at, but only the clearest one per chord."""
    chosen = []
    for chord in chords:
        hinted = [note for note in chord if _is_open(note) and note.best_chance >= ACCEPTED_CHANCE]
        if hinted:
            clearest = max(hinted, key=lambda note: note.best_chance)
            chosen.append((clearest.token, clearest.best_sign))
    return chosen


def average_chances(looks: Sequence[Mapping[str, float]]) -> dict[str, float]:
    return {sign: sum(look.get(sign, 0.0) for look in looks) / len(looks) for sign in SIGNS}


def _is_open(note: SignChances) -> bool:
    return is_pitched(note.token) and note.token.lift == NO_SIGN
