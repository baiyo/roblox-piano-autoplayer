#stellovate

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from fractions import Fraction

from roblox_piano.recognition.notation import GracePlace, Measure, NoteHead, PlacedHead

LARGEST_TIE_GAP = Fraction(1, 2)


@dataclass
class SoundingNote:
    """One key press. Tied notes are one press, and `last_*` tell how its final note is written."""

    written_start: Fraction
    start: Fraction
    duration: Fraction
    midi_pitch: int
    heads: list[NoteHead]
    awaits_tie: bool
    is_slurred: bool
    repeat_index: int
    last_head: NoteHead
    last_length: Fraction
    grace: GracePlace | None = None

    @property
    def head(self) -> NoteHead:
        return self.heads[0]

    @property
    def end(self) -> Fraction:
        return self.start + self.duration

    def move_start(self, start: Fraction) -> None:
        self.duration = self.end - start
        self.start = start
        self.last_length = min(self.last_length, self.duration)


def add_measure(
    measure: Measure,
    time: Fraction,
    repeat_index: int,
    sounding: list[SoundingNote],
) -> None:
    for placed in sorted(measure.heads, key=lambda item: (item.offset, item.grace is None)):
        head = placed.head
        if head.is_silent:
            continue
        start = time + placed.offset
        tied = _tied_predecessor(head, start, sounding) if head.ends_tie else None
        if tied is None:
            sounding.append(_press(placed, start, repeat_index))
            continue
        tied.duration = start + placed.duration - tied.start
        tied.awaits_tie = head.starts_tie
        tied.is_slurred = head.is_slurred
        tied.last_head = head
        tied.last_length = placed.duration


def without_doubles(sounding: Iterable[SoundingNote]) -> list[SoundingNote]:
    longest: dict[tuple[Fraction, int], SoundingNote] = {}
    for note in sounding:
        key = (note.start, note.midi_pitch)
        previous = longest.get(key)
        if previous is None:
            longest[key] = note
            continue
        longer, shorter = (note, previous) if note.duration > previous.duration else (previous, note)
        longer.heads.extend(shorter.heads)
        longest[key] = longer
    return sorted(longest.values(), key=lambda note: (note.start, note.midi_pitch))


def _press(placed: PlacedHead, start: Fraction, repeat_index: int) -> SoundingNote:
    head = placed.head
    return SoundingNote(
        written_start=start,
        start=start,
        duration=placed.duration,
        midi_pitch=placed.midi_pitch,
        heads=[head],
        awaits_tie=head.starts_tie,
        is_slurred=head.is_slurred,
        repeat_index=repeat_index,
        last_head=head,
        last_length=placed.duration,
        grace=placed.grace,
    )


def _tied_predecessor(
    head: NoteHead,
    start: Fraction,
    sounding: Sequence[SoundingNote],
) -> SoundingNote | None:
    waiting = [
        note
        for note in reversed(sounding)
        if note.awaits_tie
        and note.head.lane == head.lane
        and note.head.position == head.position
        and start - LARGEST_TIE_GAP <= note.end <= start
    ]
    return max(waiting, key=lambda note: note.end, default=None)
