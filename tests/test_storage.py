#stellovate

from __future__ import annotations

import json
from pathlib import Path

import pytest

from roblox_piano.score.midi import score_to_midi
from roblox_piano.score.model import Note, PedalSpan, Score, TempoChange
from roblox_piano.score.storage import ScoreFormatError, load_score, save_score, score_from_json, score_to_json

SCORE = Score(
    "堀さん",
    (Note(0.0, 60, 1.5), Note(1.0, 36, 2.0, 1, 112, True)),
    (TempoChange(0.0, 47.0),),
    (0.0, 4.0),
    ("check bar 2",),
    (PedalSpan(0.0, 2.0),),
)


def test_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "song.json"
    save_score(SCORE, path)
    assert load_score(path) == SCORE


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("midi_pitch", 128),
        ("midi_pitch", True),
        ("midi_pitch", 60.5),
        ("duration_beats", 0),
        ("start_beat", -1),
        ("start_beat", float("nan")),
        ("start_beat", "0"),
        ("extra", 1),
        ("loudness", 128),
        ("is_slurred", 1),
    ],
)
def test_bad_notes_are_rejected(field: str, value: object) -> None:
    document = json.loads(score_to_json(SCORE))
    document["notes"][0][field] = value
    with pytest.raises(ScoreFormatError):
        score_from_json(json.dumps(document))


def test_older_files_still_load() -> None:
    document = json.loads(score_to_json(SCORE))
    del document["pedal_spans"]
    for note in document["notes"]:
        del note["loudness"], note["is_slurred"]
    score = score_from_json(json.dumps(document))
    assert score.pedal_spans == ()
    assert score.notes == (Note(0.0, 60, 1.5), Note(1.0, 36, 2.0, 1))


def test_backwards_pedal_span_is_rejected() -> None:
    document = json.loads(score_to_json(SCORE))
    document["pedal_spans"][0]["start_beat"] = 3.0
    with pytest.raises(ScoreFormatError):
        score_from_json(json.dumps(document))


@pytest.mark.parametrize("text", ["", "[]", "{}", "null"])
def test_other_files_are_rejected(text: str) -> None:
    with pytest.raises(ScoreFormatError):
        score_from_json(text)


def test_midi_bytes() -> None:
    midi = score_to_midi(Score("A", (Note(1.0, 60, 1.0),), (TempoChange(0.0, 60.0),)))
    assert midi == (
        b"MThd\x00\x00\x00\x06\x00\x01\x00\x02\x01\xe0"
        b"MTrk\x00\x00\x00\x10\x00\xff\x03\x01A\x00\xff\x51\x03\x0f\x42\x40\x00\xff\x2f\x00"
        b"MTrk\x00\x00\x00\x0e\x83\x60\x90\x3c\x50\x83\x60\x80\x3c\x00\x00\xff\x2f\x00"
    )


def test_midi_velocity_follows_loudness() -> None:
    midi = score_to_midi(Score("A", (Note(0.0, 60, 1.0, loudness=112),), (TempoChange(0.0, 60.0),)))
    assert bytes([0x90, 60, 112]) in midi
