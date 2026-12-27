#stellovate

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction

from roblox_piano.recognition.held_tempo import to_beats
from roblox_piano.recognition.notation import NoteHead, Ornament

TRILL_SECONDS_PER_NOTE = 0.085
TRILL_STEPS = (Fraction(1, 2), Fraction(1, 4), Fraction(1, 8), Fraction(1, 16))
ORNAMENT_SECONDS_PER_NOTE = 0.08
LARGEST_ORNAMENT_SHARE = Fraction(1, 5)
FASTEST_REPEAT_SECONDS = 0.07
SLIDE_SECONDS_PER_NOTE = 0.06
LARGEST_SLIDE_SHARE = Fraction(3, 4)
BLACK_KEYS = frozenset({1, 3, 6, 8, 10})
DELAYED = {
    Ornament.DELAYED_TURN: Ornament.TURN,
    Ornament.DELAYED_INVERTED_TURN: Ornament.INVERTED_TURN,
}

KeyPress = tuple[Fraction, int, Fraction]


def ornamented(
    head: NoteHead,
    pitch: int,
    duration: Fraction,
    bpm: float,
    slide_target: int | None = None,
) -> list[KeyPress]:
    """The keys that one written note stands for: when each starts, its pitch and its length."""
    if head.ornament is Ornament.TRILL and head.semitones_above > 0:
        return _trill(pitch, pitch + head.semitones_above, duration, bpm)
    if head.ornament is not None and head.ornament is not Ornament.TRILL:
        return _short_ornament(head, head.ornament, pitch, duration, bpm)
    if head.tremolo_strokes > 0:
        return _repeated(pitch, head.tremolo_strokes, duration, bpm)
    if slide_target is not None:
        return _slide(pitch, slide_target, duration, bpm)
    return [(Fraction(0), pitch, duration)]


def _trill(pitch: int, upper: int, duration: Fraction, bpm: float) -> list[KeyPress]:
    step = min(
        TRILL_STEPS,
        key=lambda length: abs(float(length) * 60 / bpm - TRILL_SECONDS_PER_NOTE),
    )
    count = max(int(duration / step), 1)
    return _evenly([upper if index % 2 else pitch for index in range(count)], duration)


def _short_ornament(
    head: NoteHead,
    ornament: Ornament,
    pitch: int,
    duration: Fraction,
    bpm: float,
) -> list[KeyPress]:
    upper, lower = pitch + head.semitones_above, pitch - head.semitones_below
    step = min(to_beats(ORNAMENT_SECONDS_PER_NOTE, bpm), duration * LARGEST_ORNAMENT_SHARE)
    kind = DELAYED.get(ornament, ornament)
    pitches = {
        Ornament.UPPER_MORDENT: [pitch, upper, pitch],
        Ornament.LOWER_MORDENT: [pitch, lower, pitch],
        Ornament.TURN: [upper, pitch, lower, pitch],
        Ornament.INVERTED_TURN: [lower, pitch, upper, pitch],
    }[kind]
    if ornament in DELAYED:
        opening = duration - step * len(pitches)
        return [
            (Fraction(0), pitch, opening),
            *((opening + index * step, key, step) for index, key in enumerate(pitches)),
        ]
    held_from = step * (len(pitches) - 1)
    return [
        *((index * step, key, step) for index, key in enumerate(pitches[:-1])),
        (held_from, pitches[-1], duration - held_from),
    ]


def _repeated(pitch: int, strokes: int, duration: Fraction, bpm: float) -> list[KeyPress]:
    unit = Fraction(1, 2**strokes)
    while float(unit) * 60 / bpm < FASTEST_REPEAT_SECONDS:
        unit *= 2
    return _evenly([pitch] * max(round(duration / unit), 1), duration)


def _slide(pitch: int, target: int, duration: Fraction, bpm: float) -> list[KeyPress]:
    between = _keys_between(pitch, target)
    if not between:
        return [(Fraction(0), pitch, duration)]
    step = min(
        to_beats(SLIDE_SECONDS_PER_NOTE, bpm),
        duration * LARGEST_SLIDE_SHARE / len(between),
    )
    opening = duration - step * len(between)
    return [
        (Fraction(0), pitch, opening),
        *((opening + index * step, key, step) for index, key in enumerate(between)),
    ]


def _keys_between(pitch: int, target: int) -> list[int]:
    """A hand slides over the white keys, or over the black ones between two black keys."""
    direction = 1 if target > pitch else -1
    is_on_black_keys = pitch % 12 in BLACK_KEYS and target % 12 in BLACK_KEYS
    return [
        key
        for key in range(pitch + direction, target, direction)
        if (key % 12 in BLACK_KEYS) is is_on_black_keys
    ]


def _evenly(pitches: Sequence[int], duration: Fraction) -> list[KeyPress]:
    length = duration / len(pitches)
    return [(index * length, pitch, length) for index, pitch in enumerate(pitches)]
