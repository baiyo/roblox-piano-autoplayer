#stellovate

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction

from roblox_piano.recognition.engine.placed_notes import PlacedNote, TokenGroup
from roblox_piano.recognition.engine.staff_picture import StaffPicture
from roblox_piano.recognition.engine.stems import has_free_stem_below, has_stem_below

SECOND_VOICE = "2"
QUARTER = Fraction(1, 4)


def find_wrong_lengths(
    groups: Sequence[TokenGroup],
    notes: Sequence[PlacedNote],
    measure_ends: Sequence[Fraction],
    picture: StaffPicture,
) -> list[tuple[PlacedNote, PlacedNote | None]]:
    """List notes to change: with a note of the right length, or None for a quarter note."""
    changes: list[tuple[PlacedNote, PlacedNote | None]] = []
    for chord in _chords(notes):
        lowest = max(chord, key=lambda note: note.y)
        if len(chord) < 2:
            continue
        if _is_held_by_second_voice(lowest, groups, measure_ends, picture):
            changes.append((lowest, None))
        elif (shorter := _shared_stem_partner(lowest, chord, picture)) is not None:
            changes.append((lowest, shorter))
    return changes


def _chords(notes: Sequence[PlacedNote]) -> list[list[PlacedNote]]:
    chords: dict[tuple[int, Fraction, int], list[PlacedNote]] = {}
    for note in notes:
        if not note.is_grace:
            chords.setdefault((note.measure, note.start, note.staff), []).append(note)
    return list(chords.values())


def _is_held_by_second_voice(
    lowest: PlacedNote,
    groups: Sequence[TokenGroup],
    measure_ends: Sequence[Fraction],
    picture: StaffPicture,
) -> bool:
    if lowest.length >= QUARTER or measure_ends[lowest.measure] - lowest.start != QUARTER:
        return False
    spans = _second_voice_spans(groups, lowest)
    return (
        bool(spans)
        and max(end for _, end in spans) == lowest.start
        and has_free_stem_below(picture, lowest.x, lowest.y)
    )


def _second_voice_spans(
    groups: Sequence[TokenGroup],
    lowest: PlacedNote,
) -> list[tuple[Fraction, Fraction]]:
    voice = lowest.token.position.removesuffix(SECOND_VOICE) + SECOND_VOICE
    return [
        (group.start, group.start + length)
        for group in groups
        if group.measure == lowest.measure and not group.ends_measure
        for token, length in zip(group.tokens, group.lengths, strict=True)
        if token.position == voice and token is not lowest.token and length > 0
    ]


def _shared_stem_partner(
    lowest: PlacedNote,
    chord: Sequence[PlacedNote],
    picture: StaffPicture,
) -> PlacedNote | None:
    """One stem has one length, so a longer lowest note without its own stem was misread."""
    others = [
        note
        for note in chord
        if note is not lowest and note.token.position == lowest.token.position
    ]
    if len(others) < 2 or lowest.length > QUARTER:
        return None
    if len({note.length for note in others}) > 1 or others[0].length >= lowest.length:
        return None
    return None if has_stem_below(picture, lowest.x, lowest.y) else others[0]
