#stellovate

from __future__ import annotations

import struct
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path

from roblox_piano.score.model import Note, Score

TICKS_PER_QUARTER = 480
MICROSECONDS_PER_MINUTE = 60_000_000
MAXIMUM_MICROSECONDS_PER_QUARTER = 0xFFFFFF
QUIETEST_VELOCITY = 1
LOUDEST_VELOCITY = 127

MidiEvent = tuple[int, int, bytes]


def _to_ticks(beats: float) -> int:
    return round(beats * TICKS_PER_QUARTER)


def _to_velocity(loudness: int) -> int:
    return min(max(loudness, QUIETEST_VELOCITY), LOUDEST_VELOCITY)


def _variable_length(value: int) -> bytes:
    encoded = [value & 0x7F]
    value >>= 7
    while value:
        encoded.append((value & 0x7F) | 0x80)
        value >>= 7
    return bytes(reversed(encoded))


def _meta_event(kind: int, payload: bytes) -> bytes:
    return bytes([0xFF, kind]) + _variable_length(len(payload)) + payload


def _build_track(events: Iterable[MidiEvent]) -> bytes:
    body = bytearray()
    previous_tick = 0
    for tick, _, message in sorted(events):
        body += _variable_length(tick - previous_tick) + message
        previous_tick = tick
    body += _variable_length(0) + _meta_event(0x2F, b"")
    return b"MTrk" + struct.pack(">I", len(body)) + bytes(body)


def _tempo_track(score: Score) -> bytes:
    events: list[MidiEvent] = [(0, 0, _meta_event(0x03, score.title.encode("utf-8")))]
    for change in score.tempo_changes:
        microseconds = round(MICROSECONDS_PER_MINUTE / change.quarter_bpm)
        payload = min(microseconds, MAXIMUM_MICROSECONDS_PER_QUARTER).to_bytes(3, "big")
        events.append((_to_ticks(change.start_beat), 1, _meta_event(0x51, payload)))
    return _build_track(events)


def _staff_track(notes: list[Note], channel: int) -> bytes:
    spans_by_pitch: defaultdict[int, dict[int, int]] = defaultdict(dict)
    velocities: dict[tuple[int, int], int] = {}
    for note in notes:
        start = _to_ticks(note.start_beat)
        end = max(start + 1, _to_ticks(note.start_beat + note.duration_beats))
        spans = spans_by_pitch[note.midi_pitch]
        spans[start] = max(end, spans.get(start, 0))
        onset = (note.midi_pitch, start)
        velocities[onset] = max(_to_velocity(note.loudness), velocities.get(onset, 0))

    events: list[MidiEvent] = []
    for pitch, spans in spans_by_pitch.items():
        starts = sorted(spans)
        for start, next_start in zip(starts, [*starts[1:], None]):
            end = spans[start] if next_start is None else min(spans[start], next_start)
            events.append((start, 1, bytes([0x90 | channel, pitch, velocities[(pitch, start)]])))
            events.append((end, 0, bytes([0x80 | channel, pitch, 0])))
    return _build_track(events)


def score_to_midi(score: Score) -> bytes:
    notes_by_staff: defaultdict[int, list[Note]] = defaultdict(list)
    for note in score.notes:
        notes_by_staff[note.staff].append(note)
    tracks = [_tempo_track(score)]
    for channel, staff in enumerate(sorted(notes_by_staff)):
        tracks.append(_staff_track(notes_by_staff[staff], channel % 9))
    header = b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks), TICKS_PER_QUARTER)
    return header + b"".join(tracks)


def save_midi(score: Score, path: Path) -> None:
    path.write_bytes(score_to_midi(score))
