#stellovate

from __future__ import annotations

from collections.abc import Sequence

from roblox_piano.recognition.engine.placed_notes import PlacedNote

FAINTEST_GRACE_HEAD = 0.45


def find_false_graces(notes: Sequence[PlacedNote]) -> list[PlacedNote]:
    """List grace notes with no head in the picture, such as pencil marks and specks."""
    return [note for note in notes if note.is_grace and note.head_ink < FAINTEST_GRACE_HEAD]
