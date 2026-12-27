#stellovate

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from xml.etree.ElementTree import Element

from roblox_piano.recognition.geometry import Box
from roblox_piano.recognition.notation import NoteHead, Ornament
from roblox_piano.recognition.pitch import FLAT_LETTERS, SHARP_LETTERS, natural_pitch
from roblox_piano.score.musicxml_values import MusicXmlError, read_number

STEPS = "CDEFGAB"
NO_BOX = Box(0.0, 0.0, 0.0, 0.0)
TYPE_QUARTERS = {
    "maxima": Fraction(32),
    "long": Fraction(16),
    "breve": Fraction(8),
    "whole": Fraction(4),
    "half": Fraction(2),
    "quarter": Fraction(1),
    "eighth": Fraction(1, 2),
    "16th": Fraction(1, 4),
    "32nd": Fraction(1, 8),
    "64th": Fraction(1, 16),
    "128th": Fraction(1, 32),
    "256th": Fraction(1, 64),
}
SILENT_NOTEHEADS = frozenset({"x", "cross", "circle-x"})
ORNAMENTS = {
    "trill-mark": Ornament.TRILL,
    "shake": Ornament.TRILL,
    "inverted-mordent": Ornament.UPPER_MORDENT,
    "mordent": Ornament.LOWER_MORDENT,
    "turn": Ornament.TURN,
    "vertical-turn": Ornament.TURN,
    "inverted-turn": Ornament.INVERTED_TURN,
    "inverted-vertical-turn": Ornament.INVERTED_TURN,
    "delayed-turn": Ornament.DELAYED_TURN,
    "delayed-inverted-turn": Ornament.DELAYED_INVERTED_TURN,
}
PRINTED_SIGNS = {
    "sharp": 1,
    "flat": -1,
    "natural": 0,
    "double-sharp": 2,
    "sharp-sharp": 2,
    "flat-flat": -2,
}
UNMEASURED_STROKES = 3
MOST_STROKES = 5


@dataclass(frozen=True)
class WrittenPitch:
    """A step counts white keys from C0, so that its neighbours are one step away."""

    step: int
    alteration: int
    is_quarter_tone: bool

    @property
    def midi_pitch(self) -> int:
        return natural_pitch(self.step) + self.alteration


@dataclass
class ScaleInBar:
    """The key signature and the changed notes of this bar decide how an ornament's notes sound."""

    key: dict[int, int] = field(default_factory=dict)
    changed: dict[int, int] = field(default_factory=dict)

    def set_fifths(self, fifths: int) -> None:
        letters = SHARP_LETTERS if fifths > 0 else FLAT_LETTERS
        self.key = {letter: 1 if fifths > 0 else -1 for letter in letters[: abs(fifths)]}

    def pitch_at(self, step: int, printed_sign: int | None) -> int:
        in_force = self.changed.get(step, self.key.get(step % 7, 0))
        return natural_pitch(step) + (in_force if printed_sign is None else printed_sign)


@dataclass
class WrittenNote:
    pitch: WrittenPitch
    head: NoteHead


@dataclass
class Chord:
    """Notes that start together. The first one carries the signs for all of them."""

    element: Element
    offset: Fraction
    duration: Fraction
    notes: list[WrittenNote] = field(default_factory=list)

    @property
    def heads(self) -> tuple[NoteHead, ...]:
        return tuple(note.head for note in self.notes)


def read_pitch(note: Element) -> WrittenPitch | None:
    """A quarter tone has no key, so the note is played without that quarter."""
    pitch = note.find("pitch")
    if pitch is None:
        return None
    letter = pitch.findtext("step", "")
    if len(letter) != 1 or letter not in STEPS:
        raise MusicXmlError(f"The MusicXML has an invalid note name: {letter[:40]!r}.")
    alter = read_number(pitch, "alter", "0")
    octave = int(read_number(pitch, "octave"))
    written = WrittenPitch(
        7 * octave + STEPS.index(letter), math.trunc(alter), alter.denominator != 1
    )
    if not 0 <= written.midi_pitch <= 127:
        raise MusicXmlError(f"The MusicXML has a note outside the playable range: {letter}{octave}.")
    return written


def read_head(note: Element, pitch: WrittenPitch, staff: int, part: int) -> NoteHead:
    tie_types = {tie.get("type") for tie in note.findall("tie")}
    tie_types |= {tie.get("type") for tie in note.findall("notations/tied")}
    grace = note.find("grace")
    return NoteHead(
        NO_BOX,
        staff,
        pitch.midi_pitch,
        written_length(note),
        is_grace=grace is not None,
        starts_tie="start" in tie_types,
        ends_tie="stop" in tie_types,
        is_silent=note.findtext("notehead", "") in SILENT_NOTEHEADS,
        has_slash=grace is not None and grace.get("slash") == "yes",
        tie_lane=part,
    )


def written_length(note: Element) -> Fraction:
    return TYPE_QUARTERS.get(note.findtext("type", ""), Fraction(1))


def tremolo_strokes(tremolo: Element, note: Element) -> int:
    """How often a quarter is halved: once for every stroke and once for every flag."""
    text = (tremolo.text or "").strip()
    strokes = int(text) if text.isdecimal() else 0
    flags = 0
    length = written_length(note)
    while length < 1:
        length *= 2
        flags += 1
    return min((strokes or UNMEASURED_STROKES) + flags, MOST_STROKES)


def apply_signs(chord: Chord, scale: ScaleInBar, *, are_turns_mixed_up: bool) -> None:
    """Read the signs at a chord. An ornament is played by its highest note."""
    signs = [
        sign
        for path in ("notations/articulations/*", "notations/ornaments/*", "notations/technical/*")
        for sign in chord.element.findall(path)
    ]
    names = {sign.tag for sign in signs}
    for head in chord.heads:
        head.is_staccato = "staccato" in names or "detached-legato" in names
        head.is_tenuto = "tenuto" in names or "detached-legato" in names
        head.is_staccatissimo = not names.isdisjoint({"staccatissimo", "spiccato"})
        head.is_accented = "accent" in names
        head.is_marcato = "strong-accent" in names
        head.ends_early = "breath-mark" in names
    for sign in signs:
        if sign.tag == "tremolo" and sign.get("type", "single") in ("single", "unmeasured"):
            for head in chord.heads:
                head.tremolo_strokes = tremolo_strokes(sign, chord.element)
    ornament = _read_ornament(signs)
    if ornament is None:
        return
    if are_turns_mixed_up and ornament is Ornament.INVERTED_TURN:
        ornament = Ornament.TURN
    top = max(chord.notes, key=lambda note: note.pitch.midi_pitch)
    _set_ornament(top, ornament, _printed_signs(signs, ornament), scale)


def _read_ornament(signs: Sequence[Element]) -> Ornament | None:
    for sign in signs:
        if sign.tag == "turn" and sign.get("slash") == "yes":
            return Ornament.INVERTED_TURN
        if sign.tag in ORNAMENTS:
            return ORNAMENTS[sign.tag]
    is_wavy = any(sign.tag == "wavy-line" and sign.get("type") == "start" for sign in signs)
    return Ornament.TRILL if is_wavy else None


def _printed_signs(signs: Sequence[Element], ornament: Ornament) -> dict[str, int]:
    usual_place = "below" if ornament is Ornament.LOWER_MORDENT else "above"
    return {
        sign.get("placement", usual_place): PRINTED_SIGNS[sign.text or ""]
        for sign in signs
        if sign.tag == "accidental-mark" and (sign.text or "") in PRINTED_SIGNS
    }


def _set_ornament(
    note: WrittenNote,
    ornament: Ornament,
    printed: Mapping[str, int],
    scale: ScaleInBar,
) -> None:
    pitch, head = note.pitch, note.head
    head.ornament = ornament
    head.semitones_above = scale.pitch_at(pitch.step + 1, printed.get("above")) - pitch.midi_pitch
    head.semitones_below = pitch.midi_pitch - scale.pitch_at(pitch.step - 1, printed.get("below"))
