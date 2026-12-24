#stellovate

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence

from roblox_piano.score.model import Note

USUAL_BPM = 120
SLOW_BPM = 60
STEPS_PER_BEAT = 48
FAST_BEAT_ONSETS = 7
FAST_BEAT_SHARE = 0.05
LARGEST_ONSETS_PER_SECOND = 12
BUSY_BEAT_RANK = 0.9


def guess_bpm(notes: Sequence[Note]) -> int:
    """Pick a playable tempo for a sheet without one: runs of 32nd notes mean a slow piece."""
    counts = _onset_counts(note.start_beat for note in notes)
    fast_beats = sum(count >= FAST_BEAT_ONSETS for count in counts)
    is_slow = fast_beats > 0 and fast_beats >= FAST_BEAT_SHARE * len(counts)
    return SLOW_BPM if is_slow else USUAL_BPM


def fastest_playable_bpm(start_beats: Iterable[float]) -> int | None:
    """Limit an estimated tempo so that the busy beats stay within reach of real fingers."""
    counts = _onset_counts(start_beats)
    if not counts:
        return None
    return round(60 * LARGEST_ONSETS_PER_SECOND / counts[int(BUSY_BEAT_RANK * len(counts))])


def _onset_counts(start_beats: Iterable[float]) -> list[int]:
    onsets_by_beat: defaultdict[int, set[int]] = defaultdict(set)
    for start_beat in start_beats:
        onset = round(start_beat * STEPS_PER_BEAT)
        onsets_by_beat[onset // STEPS_PER_BEAT].add(onset)
    return sorted(len(onsets) for onsets in onsets_by_beat.values())
