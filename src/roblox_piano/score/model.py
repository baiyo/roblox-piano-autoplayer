#stellovate

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, order=True)
class Note:
    start_beat: float
    midi_pitch: int
    duration_beats: float
    staff: int = 0


@dataclass(frozen=True, order=True)
class TempoChange:
    start_beat: float
    quarter_bpm: float


@dataclass(frozen=True)
class Score:
    title: str
    notes: tuple[Note, ...]
    tempo_changes: tuple[TempoChange, ...]
    measure_starts: tuple[float, ...] = ()
    warnings: tuple[str, ...] = field(default=())
