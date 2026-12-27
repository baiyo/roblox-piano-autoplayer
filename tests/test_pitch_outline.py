#stellovate

from roblox_piano.gui.pitch_outline import pitch_outline
from roblox_piano.playback.key_map import load_key_map
from roblox_piano.playback.scheduler import build_schedule
from roblox_piano.score.model import Note, Score, TempoChange


def outline_of(notes: tuple[Note, ...], columns: int) -> tuple[tuple[float, float] | None, ...]:
    score = Score("test", notes, (TempoChange(0.0, 60.0),))
    return pitch_outline(build_schedule(score, load_key_map()), columns)


def test_outline_shows_the_range_of_notes_and_the_silence() -> None:
    notes = (Note(0.0, 48, 1.0), Note(0.0, 60, 1.0), Note(3.0, 72, 1.0))
    assert outline_of(notes, 4) == ((0.0, 0.5), None, None, (1.0, 1.0))


def test_outline_of_one_pitch_or_no_notes() -> None:
    assert outline_of((Note(0.0, 60, 1.0),), 2) == ((0.0, 0.0), None)
    assert outline_of((), 2) == (None, None)
