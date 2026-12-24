#stellovate

from __future__ import annotations

import json
import math
from pathlib import Path

from roblox_piano.score.model import Note, Score, TempoChange

FORMAT_VERSION = 1
MAXIMUM_FILE_BYTES = 20_000_000
MAXIMUM_BEAT = 1_000_000.0
MAXIMUM_QUARTER_BPM = 1_000.0
MAXIMUM_MIDI_PITCH = 127
MAXIMUM_STAFF = 63

SCORE_FIELDS = frozenset(
    {
        "format_version",
        "title",
        "tempo_changes",
        "measure_starts",
        "notes",
        "warnings",
    }
)
NOTE_FIELDS = frozenset({"start_beat", "midi_pitch", "duration_beats", "staff"})
TEMPO_FIELDS = frozenset({"start_beat", "quarter_bpm"})


class ScoreFormatError(ValueError):
    pass


def _read_object(value: object, fields: frozenset[str], place: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ScoreFormatError(f"{place} must be an object.")
    if set(value) != fields:
        raise ScoreFormatError(f"{place} must have exactly these fields: {', '.join(sorted(fields))}.")
    return value


def _read_list(value: object, place: str) -> list[object]:
    if not isinstance(value, list):
        raise ScoreFormatError(f"{place} must be a list.")
    return value


def _read_text(value: object, place: str) -> str:
    if not isinstance(value, str):
        raise ScoreFormatError(f"{place} must be text.")
    return value


def _read_number(value: object, place: str, maximum: float, allow_zero: bool) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ScoreFormatError(f"{place} must be a number.")
    is_high_enough = value >= 0 if allow_zero else value > 0
    if not math.isfinite(value) or not is_high_enough or value > maximum:
        raise ScoreFormatError(f"{place} is out of range: {value}.")
    return float(value)


def _read_integer(value: object, place: str, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= maximum:
        raise ScoreFormatError(f"{place} must be a whole number from 0 to {maximum}.")
    return value


def _read_note(value: object, place: str) -> Note:
    data = _read_object(value, NOTE_FIELDS, place)
    return Note(
        start_beat=_read_number(data["start_beat"], f"{place} start_beat", MAXIMUM_BEAT, True),
        midi_pitch=_read_integer(data["midi_pitch"], f"{place} midi_pitch", MAXIMUM_MIDI_PITCH),
        duration_beats=_read_number(
            data["duration_beats"],
            f"{place} duration_beats",
            MAXIMUM_BEAT,
            False,
        ),
        staff=_read_integer(data["staff"], f"{place} staff", MAXIMUM_STAFF),
    )


def _read_tempo_change(value: object, place: str) -> TempoChange:
    data = _read_object(value, TEMPO_FIELDS, place)
    return TempoChange(
        start_beat=_read_number(data["start_beat"], f"{place} start_beat", MAXIMUM_BEAT, True),
        quarter_bpm=_read_number(
            data["quarter_bpm"],
            f"{place} quarter_bpm",
            MAXIMUM_QUARTER_BPM,
            False,
        ),
    )


def score_from_json(text: str) -> Score:
    try:
        document: object = json.loads(text)
    except (json.JSONDecodeError, RecursionError) as error:
        raise ScoreFormatError(f"This is not valid JSON: {error}") from error
    data = _read_object(document, SCORE_FIELDS, "The song file")
    if data["format_version"] != FORMAT_VERSION:
        raise ScoreFormatError(f"format_version must be {FORMAT_VERSION}.")
    return Score(
        title=_read_text(data["title"], "title"),
        notes=tuple(
            _read_note(item, f"Note {number}")
            for number, item in enumerate(_read_list(data["notes"], "notes"), start=1)
        ),
        tempo_changes=tuple(
            _read_tempo_change(item, f"Tempo change {number}")
            for number, item in enumerate(_read_list(data["tempo_changes"], "tempo_changes"), start=1)
        ),
        measure_starts=tuple(
            _read_number(item, f"Measure start {number}", MAXIMUM_BEAT, True)
            for number, item in enumerate(_read_list(data["measure_starts"], "measure_starts"), start=1)
        ),
        warnings=tuple(
            _read_text(item, f"Warning {number}")
            for number, item in enumerate(_read_list(data["warnings"], "warnings"), start=1)
        ),
    )


def score_to_json(score: Score) -> str:
    document = {
        "format_version": FORMAT_VERSION,
        "title": score.title,
        "tempo_changes": [
            {
                "start_beat": change.start_beat,
                "quarter_bpm": change.quarter_bpm,
            }
            for change in score.tempo_changes
        ],
        "measure_starts": list(score.measure_starts),
        "notes": [
            {
                "start_beat": note.start_beat,
                "midi_pitch": note.midi_pitch,
                "duration_beats": note.duration_beats,
                "staff": note.staff,
            }
            for note in score.notes
        ],
        "warnings": list(score.warnings),
    }
    return json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def load_score(path: Path) -> Score:
    if path.stat().st_size > MAXIMUM_FILE_BYTES:
        raise ScoreFormatError("The song file is too large.")
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise ScoreFormatError("The song file is not UTF-8 text.") from error
    return score_from_json(text)


def save_score(score: Score, path: Path) -> None:
    path.write_text(score_to_json(score), encoding="utf-8")
