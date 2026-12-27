#stellovate

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from fractions import Fraction

from roblox_piano.recognition.grace_timing import Landing
from roblox_piano.recognition.held_tempo import PAUSE_BEATS, bpm_at, to_beats
from roblox_piano.recognition.notation import NoteHead
from roblox_piano.recognition.ornaments import ornamented
from roblox_piano.recognition.sounding_note import SoundingNote
from roblox_piano.score.model import Note, TempoChange

STACCATO_LENGTH = Fraction(1, 2)
STACCATISSIMO_LENGTH = Fraction(1, 4)
PORTATO_LENGTH = Fraction(3, 4)
BREATH_SECONDS = 0.25
LARGEST_BREATH_SHARE = Fraction(1, 4)
ARPEGGIO_SECONDS_PER_NOTE = 0.04
LARGEST_ARPEGGIO_SHARE = Fraction(1, 2)


class NoteShaper:
    """Apply the signs that change how long a note is held or which keys it stands for."""

    def __init__(
        self,
        tempo_changes: Sequence[TempoChange],
        grace_starts: Mapping[Landing, Fraction],
        pauses: Collection[Fraction],
        pitches: Mapping[int, int],
    ) -> None:
        self._tempo_changes = tempo_changes
        self._grace_starts = grace_starts
        self._pauses = pauses
        self._pitches = pitches

    def shape(self, sounding: Sequence[SoundingNote], loudness: Sequence[int]) -> list[Note]:
        delays = self._arpeggio_delays(sounding)
        notes: list[Note] = []
        for note, level in zip(sounding, loudness):
            head = note.head
            delay = delays.get(id(note), Fraction(0))
            start = note.start + delay
            presses = ornamented(
                head,
                note.midi_pitch,
                self._held_length(note) - delay * self._length_share(note.last_head),
                bpm_at(self._tempo_changes, float(note.start)),
                self._pitches.get(id(head.slides_to)),
            )
            notes.extend(
                Note(
                    float(start + offset),
                    pitch,
                    float(length),
                    head.staff,
                    level,
                    note.is_slurred,
                )
                for offset, pitch, length in presses
            )
        return sorted(notes)

    def _held_length(self, note: SoundingNote) -> Fraction:
        end = note.end
        is_repeating = note.head.ornament is not None or note.head.tremolo_strokes > 0
        if is_repeating and note.grace is None:  # Grace notes would find their own row here.
            end = self._grace_starts.get((note.head.staff, note.end), note.end)
        length = end - note.start
        last_length = min(note.last_length, length)
        length -= last_length * (1 - self._length_share(note.last_head))
        if note.last_head.ends_early:
            bpm = bpm_at(self._tempo_changes, float(note.start))
            length -= min(to_beats(BREATH_SECONDS, bpm), last_length * LARGEST_BREATH_SHARE)
        if note.end in self._pauses:
            length = max(min(length, note.duration - PAUSE_BEATS), length / 2)
        return length

    def _length_share(self, head: NoteHead) -> Fraction:
        if head.is_staccatissimo:
            return STACCATISSIMO_LENGTH
        if head.is_staccato:
            return PORTATO_LENGTH if head.is_tenuto else STACCATO_LENGTH
        return Fraction(1)

    def _arpeggio_delays(self, sounding: Sequence[SoundingNote]) -> dict[int, Fraction]:
        chords: defaultdict[tuple[Fraction, int, int], list[SoundingNote]] = defaultdict(list)
        for note in sounding:
            if note.head.arpeggio is not None:
                chords[note.start, note.repeat_index, note.head.arpeggio].append(note)
        delays: dict[int, Fraction] = {}
        for (start, _, _), chord in chords.items():
            shortest = min(note.duration for note in chord)
            step = min(
                to_beats(ARPEGGIO_SECONDS_PER_NOTE, bpm_at(self._tempo_changes, float(start))),
                shortest * LARGEST_ARPEGGIO_SHARE / len(chord),
            )
            is_rolled_down = any(note.head.is_rolled_down for note in chord)
            ordered = sorted(chord, key=lambda item: item.midi_pitch, reverse=is_rolled_down)
            for index, note in enumerate(ordered):
                delays[id(note)] = index * step
        return delays
