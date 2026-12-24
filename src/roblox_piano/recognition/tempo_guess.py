#stellovate

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence

from roblox_piano.score.model import Note

USUAL_BPM = 120
SLOW_BPM = 60
STEPS_PER_BEAT = 48
FAST_BEAT_ONSETS = 7
FAST_BEAT_SHARE = 0.05


def guess_bpm(notes: Sequence[Note]) -> int:
    """Pick a playable tempo for a sheet without one: runs of 32nd notes mean a slow piece."""
    onsets_by_beat: defaultdict[int, set[int]] = defaultdict(set)
    for note in notes:
        onset = round(note.start_beat * STEPS_PER_BEAT)
        onsets_by_beat[onset // STEPS_PER_BEAT].add(onset)
    fast_beats = sum(len(onsets) >= FAST_BEAT_ONSETS for onsets in onsets_by_beat.values())
    is_slow = fast_beats > 0 and fast_beats >= FAST_BEAT_SHARE * len(onsets_by_beat)
    return SLOW_BPM if is_slow else USUAL_BPM
