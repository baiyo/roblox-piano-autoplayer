#stellovate

from __future__ import annotations

from collections.abc import Sequence

from roblox_piano.recognition.notation import Accidental, Clef, NoteHead

NATURAL_SEMITONES = (0, 2, 4, 5, 7, 9, 11)
SHARP_LETTERS = (3, 0, 4, 1, 5, 2, 6)
FLAT_LETTERS = (6, 2, 5, 1, 4, 0, 3)
ATTACHED_GAP = 0.5


class StaffPitchReader:
    def __init__(self, staff: int) -> None:
        self._clef = Clef(0.0, staff, 32, 2)
        self._key: dict[int, int] = {}
        self._measure_alterations: dict[int, int] = {}

    def begin_system(self, has_clef: bool) -> None:
        if has_clef:
            self._key = {}

    def begin_measure(self) -> None:
        self._measure_alterations = {}

    def set_clef(self, clef: Clef) -> None:
        self._clef = clef

    def read_key(
        self,
        accidentals: Sequence[Accidental],
        heads: Sequence[NoteHead],
        space: float,
    ) -> tuple[dict[int, int], list[Accidental]] | None:
        run: list[Accidental] = []
        for accidental in accidentals:
            is_note_accidental = any(
                head.position == accidental.position
                and -0.1 * space < head.box.x0 - accidental.box.x1 < ATTACHED_GAP * space
                for head in heads
            )
            is_detached = bool(run) and accidental.box.x0 - run[-1].box.x1 > 1.5 * space
            if is_note_accidental or is_detached:
                break
            run.append(accidental)
        naturals = 0
        while naturals < len(run) and run[naturals].alteration == 0:
            naturals += 1
        signature = run[naturals:]
        if not signature:
            cancelled = {self._clef.step_at(accidental.position) % 7 for accidental in run}
            return ({}, run) if naturals and cancelled == set(self._key) else None
        alteration = signature[0].alteration
        order = {1: SHARP_LETTERS, -1: FLAT_LETTERS}.get(alteration)
        if order is None:
            return None
        letters = [self._clef.step_at(accidental.position) % 7 for accidental in signature]
        count = 0
        while (
            count < min(len(letters), len(order))
            and letters[count] == order[count]
            and signature[count].alteration == alteration
        ):
            count += 1
        if count == 0:
            return None
        key = {letter: alteration for letter in order[:count]}
        return key, run[: naturals + count]

    def set_key(self, key: dict[int, int]) -> None:
        self._key = key

    def pitch_of(self, head: NoteHead) -> int:
        head.is_silent = head.is_silent or self._clef.is_percussion
        step = self._clef.step_at(head.position)
        if head.accidental is not None:
            self._measure_alterations[step] = head.accidental
        alteration = self._measure_alterations.get(step, self._key.get(step % 7, 0))
        pitch = natural_pitch(step) + alteration
        if head.ornament is not None:
            head.semitones_above = self._neighbour(step + 1, head.sign_above) - pitch
            head.semitones_below = pitch - self._neighbour(step - 1, head.sign_below)
        return pitch

    def _neighbour(self, step: int, printed_sign: int | None) -> int:
        """The next note of the scale, changed by the sign at the ornament or in this bar."""
        in_force = self._measure_alterations.get(step, self._key.get(step % 7, 0))
        return natural_pitch(step) + (in_force if printed_sign is None else printed_sign)


def natural_pitch(step: int) -> int:
    return 12 * (step // 7 + 1) + NATURAL_SEMITONES[step % 7]


def attach_accidentals(
    accidentals: Sequence[Accidental],
    heads: Sequence[NoteHead],
    space: float,
) -> None:
    for accidental in accidentals:
        owners = [
            head
            for head in heads
            if head.staff == accidental.staff
            and head.position == accidental.position
            and -0.1 * space < head.box.x0 - accidental.box.x1 < 5 * space
        ]
        if owners:
            min(owners, key=lambda head: head.box.x0).accidental = accidental.alteration
