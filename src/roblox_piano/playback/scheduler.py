#stellovate

from __future__ import annotations

import random
from bisect import bisect_right
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import IntEnum

from roblox_piano.playback.key_map import KeyMap, KeyStroke
from roblox_piano.playback.piano_panel import FULL_LOUDNESS
from roblox_piano.playback.tempo_map import TempoMap
from roblox_piano.score.model import Note, PedalSpan, Score

MINIMUM_HOLD_SECONDS = 0.03
RESTRIKE_GAP_SECONDS = 0.03
SLUR_OVERLAP_SECONDS = 0.05
TIME_DECIMALS = 4
DEFAULT_HUMANISE_SECONDS = 0.012


class KeyAction(IntEnum):
    RELEASE = 0
    PRESS = 1


@dataclass(frozen=True)
class KeyEvent:
    time_seconds: float
    action: KeyAction
    stroke: KeyStroke
    midi_pitch: int
    loudness: int


@dataclass(frozen=True)
class ScheduleOptions:
    speed: float = 1.0
    transpose: int = 0
    humanise_seconds: float = 0.0
    humanise_seed: int = 0


@dataclass(frozen=True)
class Schedule:
    events: tuple[KeyEvent, ...]
    out_of_range_notes: tuple[Note, ...]

    @property
    def duration_seconds(self) -> float:
        return self.events[-1].time_seconds if self.events else 0.0


@dataclass(frozen=True)
class _TimedStroke:
    start_seconds: float
    end_seconds: float
    midi_pitch: int
    stroke: KeyStroke
    loudness: int


def _sounding_end_beat(note: Note, pedal_spans: Sequence[PedalSpan]) -> float:
    end_beat = note.start_beat + note.duration_beats
    index = bisect_right(pedal_spans, end_beat, key=lambda span: span.start_beat) - 1
    if index < 0 or pedal_spans[index].start_beat == end_beat:
        return end_beat
    return max(end_beat, pedal_spans[index].end_beat)


def _merge_unisons(strokes: list[_TimedStroke]) -> list[_TimedStroke]:
    merged: dict[tuple[float, int], _TimedStroke] = {}
    for stroke in strokes:
        identity = (stroke.start_seconds, stroke.midi_pitch)
        existing = merged.get(identity, stroke)
        merged[identity] = replace(
            existing,
            end_seconds=max(existing.end_seconds, stroke.end_seconds),
            loudness=max(existing.loudness, stroke.loudness),
        )
    return sorted(merged.values(), key=lambda item: (item.start_seconds, item.midi_pitch))


def _separate_strikes(strokes: list[_TimedStroke]) -> list[_TimedStroke]:
    separated: list[_TimedStroke] = []
    for stroke in _merge_unisons(strokes):
        start = stroke.start_seconds
        if separated:
            previous = separated[-1]
            earliest_start = previous.start_seconds + MINIMUM_HOLD_SECONDS + RESTRIKE_GAP_SECONDS
            start = max(start, earliest_start)
            latest_release = start - RESTRIKE_GAP_SECONDS
            separated[-1] = replace(
                previous,
                end_seconds=min(previous.end_seconds, latest_release),
            )
        end = max(stroke.end_seconds, start + MINIMUM_HOLD_SECONDS)
        separated.append(replace(stroke, start_seconds=start, end_seconds=end))
    return separated


def _opening_beat(score: Score) -> float:
    first_beat = min((note.start_beat for note in score.notes), default=0.0)
    return max((start for start in score.measure_starts if start <= first_beat), default=0.0)


def build_schedule(
    score: Score,
    key_map: KeyMap,
    options: ScheduleOptions = ScheduleOptions(),
) -> Schedule:
    tempo_map = TempoMap(score.tempo_changes)
    opening_seconds = tempo_map.seconds_at(_opening_beat(score))
    pedal_spans = sorted(score.pedal_spans)
    has_dynamics = len({note.loudness for note in score.notes}) > 1
    jitter_source = random.Random(options.humanise_seed)
    jitter_by_beat: dict[float, float] = {}
    strokes_by_key: defaultdict[str, list[_TimedStroke]] = defaultdict(list)
    out_of_range_notes: list[Note] = []

    for note in sorted(score.notes):
        midi_pitch = note.midi_pitch + options.transpose
        stroke = key_map.get(midi_pitch)
        if stroke is None:
            out_of_range_notes.append(note)
            continue
        if note.start_beat not in jitter_by_beat:
            jitter_by_beat[note.start_beat] = jitter_source.uniform(
                -options.humanise_seconds,
                options.humanise_seconds,
            )
        jitter = jitter_by_beat[note.start_beat]
        start = (tempo_map.seconds_at(note.start_beat) - opening_seconds) / options.speed
        end_beat = _sounding_end_beat(note, pedal_spans)
        end = (tempo_map.seconds_at(end_beat) - opening_seconds) / options.speed
        if note.is_slurred:
            end += SLUR_OVERLAP_SECONDS
        strokes_by_key[stroke.physical_key].append(
            _TimedStroke(
                start_seconds=round(max(0.0, start + jitter), TIME_DECIMALS),
                end_seconds=end,
                midi_pitch=midi_pitch,
                stroke=stroke,
                loudness=note.loudness if has_dynamics else FULL_LOUDNESS,
            )
        )

    events: list[KeyEvent] = []
    for strokes in strokes_by_key.values():
        for timed in _separate_strikes(strokes):
            press_time = round(timed.start_seconds, TIME_DECIMALS)
            release_time = round(timed.end_seconds, TIME_DECIMALS)
            for time_seconds, action in (
                (press_time, KeyAction.PRESS),
                (release_time, KeyAction.RELEASE),
            ):
                events.append(
                    KeyEvent(
                        time_seconds,
                        action,
                        timed.stroke,
                        timed.midi_pitch,
                        timed.loudness,
                    )
                )
    events.sort(key=lambda event: (event.time_seconds, event.action, event.midi_pitch))
    return Schedule(tuple(events), tuple(out_of_range_notes))
