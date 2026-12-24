#stellovate

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Sequence

from roblox_piano.score.model import TempoChange

DEFAULT_QUARTER_BPM = 120.0


class TempoMap:
    def __init__(self, tempo_changes: Sequence[TempoChange]) -> None:
        changes = sorted(tempo_changes)
        first_bpm = changes[0].quarter_bpm if changes else DEFAULT_QUARTER_BPM
        self._beats: list[float] = [0.0]
        self._seconds: list[float] = [0.0]
        self._seconds_per_beat: list[float] = [60.0 / first_bpm]
        for change in changes:
            start_beat = max(0.0, change.start_beat)
            self._seconds.append(self.seconds_at(start_beat))
            self._beats.append(start_beat)
            self._seconds_per_beat.append(60.0 / change.quarter_bpm)

    def seconds_at(self, beat: float) -> float:
        index = max(0, bisect_right(self._beats, beat) - 1)
        return self._seconds[index] + (beat - self._beats[index]) * self._seconds_per_beat[index]
