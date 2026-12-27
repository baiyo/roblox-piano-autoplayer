#stellovate

from roblox_piano.gui.sounding_notes import SoundingNotes
from roblox_piano.playback.key_map import load_key_map
from roblox_piano.playback.scheduler import build_schedule
from roblox_piano.score.model import Note, Score, TempoChange

NOTES = (Note(0.0, 60, 1.0), Note(0.0, 64, 3.0), Note(2.0, 67, 0.01))


def follow() -> SoundingNotes:
    score = Score("test", NOTES, (TempoChange(0.0, 60.0),))
    return SoundingNotes(build_schedule(score, load_key_map()))


def test_keys_are_down_only_while_their_notes_last() -> None:
    notes = follow()
    assert notes.move_to(0.5) == {60, 64}
    assert notes.move_to(1.5) == {64}
    assert notes.move_to(3.5) == set()


def test_a_note_that_ended_between_two_looks_still_shows_once() -> None:
    notes = follow()
    notes.move_to(1.99)
    assert notes.move_to(2.05) == {64, 67}
    assert notes.move_to(2.1) == {64}


def test_jumping_back_starts_from_the_right_keys() -> None:
    notes = follow()
    notes.move_to(3.5)
    assert notes.move_to(0.5) == {60, 64}


def test_jumping_ahead_does_not_flash_skipped_notes() -> None:
    assert follow().move_to(2.9) == {64}
