#stellovate

from __future__ import annotations

from dataclasses import dataclass, field

DEFAULT_LOUDNESS = 80


@dataclass(frozen=True, order=True)
class Note:
    start_beat: float
    midi_pitch: int
    duration_beats: float
    staff: int = 0
    loudness: int = DEFAULT_LOUDNESS
    is_slurred: bool = False


@dataclass(frozen=True, order=True)
class TempoChange:
    start_beat: float
    quarter_bpm: float


@dataclass(frozen=True, order=True)
class PedalSpan:
    start_beat: float
    end_beat: float


@dataclass(frozen=True)
class Score:
    title: str
    notes: tuple[Note, ...]
    tempo_changes: tuple[TempoChange, ...]
    measure_starts: tuple[float, ...] = ()
    warnings: tuple[str, ...] = field(default=())
    pedal_spans: tuple[PedalSpan, ...] = ()
