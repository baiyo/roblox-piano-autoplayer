#stellovate

from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict

from roblox_piano.playback.key_map import KeyMap
from roblox_piano.score.model import Score

FALLBACK_MEASURE_BEATS = 4.0
BEAT_DECIMALS = 4


def _measure_index(beat: float, measure_starts: tuple[float, ...]) -> int:
    if not measure_starts:
        return int(beat // FALLBACK_MEASURE_BEATS)
    return bisect_right(measure_starts, beat + 10**-BEAT_DECIMALS)


def format_text_sheet(score: Score, key_map: KeyMap, transpose: int = 0) -> str:
    pitches_by_beat: defaultdict[float, set[int]] = defaultdict(set)
    for note in score.notes:
        midi_pitch = note.midi_pitch + transpose
        if midi_pitch in key_map:
            pitches_by_beat[round(note.start_beat, BEAT_DECIMALS)].add(midi_pitch)

    groups_by_measure: defaultdict[int, list[str]] = defaultdict(list)
    for beat, pitches in sorted(pitches_by_beat.items()):
        labels = "".join(key_map[pitch].label for pitch in sorted(pitches))
        group = f"[{labels}]" if len(pitches) > 1 else labels
        groups_by_measure[_measure_index(beat, score.measure_starts)].append(group)
    return "\n".join(" ".join(groups) for _, groups in sorted(groups_by_measure.items()))
