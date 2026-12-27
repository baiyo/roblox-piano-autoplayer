#stellovate

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from xml.etree.ElementTree import Element

from roblox_piano.recognition.alternation import alternating_heads
from roblox_piano.recognition.grace_timing import leaning_length
from roblox_piano.recognition.notation import (
    GracePlace,
    Mark,
    MarkKind,
    Measure,
    NavigationKind,
    NoteHead,
    PlacedHead,
)
from roblox_piano.score.musicxml_directions import JUMP_SIGNS, DirectionReader
from roblox_piano.score.musicxml_notes import (
    Chord,
    ScaleInBar,
    WrittenNote,
    apply_signs,
    read_head,
    read_pitch,
    tremolo_strokes,
    written_length,
)
from roblox_piano.score.musicxml_values import MusicXmlError, read_number

MAX_REPEAT_TIMES = 8
SHARED_ARPEGGIO = 1000
QUARTER_TONE_WARNING = "Quarter tones are played as the nearest piano key."


@dataclass
class LabelledMeasure(Measure):
    label: str = ""
    nominal_length: Fraction | None = None
    may_be_short: bool = False


class PartReader:
    """Read one instrument, bar by bar, into the measures that all instruments share."""

    def __init__(
        self,
        part_index: int,
        first_staff: int,
        measures: Sequence[LabelledMeasure],
        is_scan: bool,
    ) -> None:
        self.staff_count = 1
        self.warnings: list[str] = []
        self._part_index = part_index
        self._first_staff = first_staff
        self._measures = measures
        self._is_scan = is_scan
        self._divisions = Fraction(1)
        self._nominal_length: Fraction | None = None
        self._active_endings: frozenset[int] = frozenset()
        self._cursor = Fraction(0)
        self._chord: Chord | None = None
        self._grace_chords: list[Chord] = []
        self._tremolo_start: Chord | None = None
        self._directions = DirectionReader()
        self._scale = ScaleInBar()
        self._open_slurs: dict[str, str] = {}
        self._open_slides: dict[str, Chord] = {}
        self._repeated_bars: dict[int, int] = {}

    def read_measure(self, element: Element, index: int) -> None:
        measure = self._measures[index]
        self._cursor = Fraction(0)
        self._scale.changed = {}
        self._directions.begin_measure()
        measure.may_be_short = measure.may_be_short or element.get("implicit") == "yes"
        has_pause_at_end = False
        for child in element:
            if child.tag == "attributes":
                self._read_attributes(child)
            elif child.tag == "note":
                self._read_note(child, measure)
            elif child.tag in ("backup", "forward"):
                self._finish_voice(measure)
                distance = self._read_duration(child)
                is_forward = child.tag == "forward"
                self._cursor = max(self._cursor + (distance if is_forward else -distance), Fraction(0))
            elif child.tag in ("direction", "sound"):
                self._read_direction(child, measure)
            elif child.tag == "barline":
                self._read_barline(child, measure)
                has_pause_at_end |= child.find("fermata") is not None
            measure.length = max(measure.length, self._cursor)
        self._finish_voice(measure)
        self._directions.place_loudness_marks(measure, self._staves())
        self._copy_repeated_bars(index)
        if has_pause_at_end:
            measure.marks.append((measure.length, Mark(0.0, MarkKind.PAUSE)))
        measure.nominal_length = measure.nominal_length or self._nominal_length

    def _staves(self) -> range:
        return range(self._first_staff, self._first_staff + self.staff_count)

    def _read_attributes(self, element: Element) -> None:
        if element.find("divisions") is not None:
            self._divisions = read_number(element, "divisions")
            if self._divisions <= 0:
                raise MusicXmlError("The MusicXML has an invalid note length unit.")
        if element.find("staves") is not None:
            self.staff_count = max(self.staff_count, int(read_number(element, "staves")))
        if element.find("key/fifths") is not None:
            self._scale.set_fifths(int(read_number(element, "key/fifths")))
        beats = element.findtext("time/beats", "")
        beat_type = element.findtext("time/beat-type", "")
        if beats.isdecimal() and beat_type.isdecimal() and int(beat_type) > 0:
            self._nominal_length = Fraction(int(beats) * 4, int(beat_type))
        for style in element.findall("measure-style"):
            self._read_measure_style(style)

    def _read_measure_style(self, style: Element) -> None:
        repeated = style.find("measure-repeat")
        if repeated is None:
            return
        number = style.get("number", "")
        staves = [self._first_staff + int(number) - 1] if number.isdecimal() else self._staves()
        text = (repeated.text or "").strip()
        for staff in staves:
            self._repeated_bars.pop(staff, None)
            if repeated.get("type") == "start":
                self._repeated_bars[staff] = int(text) if text.isdecimal() else 1

    def _copy_repeated_bars(self, index: int) -> None:
        measure = self._measures[index]
        for staff, distance in self._repeated_bars.items():
            is_written_out = any(placed.head.staff == staff for placed in measure.heads)
            if is_written_out or not 0 < distance <= index:
                continue
            source = self._measures[index - distance]
            measure.heads.extend(placed for placed in source.heads if placed.head.staff == staff)
            measure.length = max(measure.length, source.length)

    def _read_duration(self, element: Element) -> Fraction:
        return read_number(element, "duration") / self._divisions

    def _read_note(self, element: Element, measure: LabelledMeasure) -> None:
        is_grace = element.find("grace") is not None
        is_cue = element.find("cue") is not None
        staff = self._read_staff(element)
        if element.find("chord") is None:
            self._finish_chord(measure)
            duration = Fraction(0) if is_grace else self._read_duration(element)
            self._chord = Chord(element, self._cursor, duration)
            self._cursor += duration
        for dynamics in element.findall("notations/dynamics"):
            offset = self._chord.offset if self._chord is not None else self._cursor
            self._directions.read_dynamics(dynamics, offset, staff)
        pitch = read_pitch(element)
        if pitch is None or is_cue or self._chord is None:
            return
        if pitch.is_quarter_tone and QUARTER_TONE_WARNING not in self.warnings:
            self.warnings.append(QUARTER_TONE_WARNING)
        self._scale.changed[pitch.step] = pitch.alteration
        head = read_head(element, pitch, staff, self._part_index)
        head.has_slash = head.has_slash or self._is_scan
        arpeggio = element.find("notations/arpeggiate")
        if arpeggio is not None:
            number = arpeggio.get("number", "")
            head.arpeggio = int(number) if number.isdecimal() else SHARED_ARPEGGIO + staff
            head.is_rolled_down = arpeggio.get("direction") == "down"
        self._chord.notes.append(WrittenNote(pitch, head))

    def _finish_voice(self, measure: LabelledMeasure) -> None:
        self._finish_chord(measure)
        self._place_grace_notes(measure, self._cursor, None)

    def _finish_chord(self, measure: LabelledMeasure) -> None:
        chord, self._chord = self._chord, None
        if chord is None:
            return
        self._read_pauses(chord, measure)
        is_slurred = self._read_slurs(chord.element)
        if not chord.notes:
            if chord.duration > 0:
                self._place_grace_notes(measure, chord.offset, None)
            return
        apply_signs(chord, self._scale, are_turns_mixed_up=self._is_scan)
        for head in chord.heads:
            head.is_slurred = is_slurred
        self._read_slides(chord)
        if chord.heads[0].is_grace:
            self._grace_chords.append(chord)
            return
        self._place_grace_notes(measure, chord.offset, chord)
        if chord.duration > 0:
            self._place_chord(chord, measure)

    def _place_chord(self, chord: Chord, measure: LabelledMeasure) -> None:
        measure.heads.extend(
            PlacedHead(chord.offset, chord.duration, note.pitch.midi_pitch, note.head)
            for note in chord.notes
        )
        tremolo = chord.element.find("notations/ornaments/tremolo")
        kind = tremolo.get("type") if tremolo is not None else None
        if kind == "start":
            self._tremolo_start = chord
        elif kind == "stop" and tremolo is not None and self._tremolo_start is not None:
            first, self._tremolo_start = self._tremolo_start, None
            self._alternate(first, chord, tremolo, measure)

    def _alternate(
        self,
        first: Chord,
        second: Chord,
        tremolo: Element,
        measure: LabelledMeasure,
    ) -> None:
        end = second.offset + second.duration
        if first.offset + first.duration != second.offset:
            return
        own = {id(head) for chord in (first, second) for head in chord.heads}
        measure.heads = [placed for placed in measure.heads if id(placed.head) not in own]
        unit = Fraction(1, 2 ** tremolo_strokes(tremolo, second.element))
        sides = [
            [(note.pitch.midi_pitch, note.head) for note in chord.notes] for chord in (first, second)
        ]
        measure.heads.extend(alternating_heads(sides[0], sides[1], first.offset, end, unit))

    def _place_grace_notes(
        self,
        measure: LabelledMeasure,
        target: Fraction,
        decorated: Chord | None,
    ) -> None:
        graces, self._grace_chords = self._grace_chords, []
        for index, chord in enumerate(graces):
            leaning = Fraction(0)
            if decorated is not None and not chord.heads[0].has_slash and len(graces) == 1:
                leaning = leaning_length(written_length(chord.element), decorated.duration)
            place = GracePlace(
                len(graces) - index,
                min(head.staff for head in chord.heads),
                decorated.heads if decorated is not None else (),
                leaning,
            )
            measure.heads.extend(
                PlacedHead(target, Fraction(0), note.pitch.midi_pitch, note.head, place)
                for note in chord.notes
            )

    def _read_pauses(self, chord: Chord, measure: LabelledMeasure) -> None:
        if chord.element.find("notations/fermata") is not None:
            measure.marks.append((chord.offset, Mark(0.0, MarkKind.HOLD)))
        if chord.element.find("notations/articulations/caesura") is not None:
            end = chord.offset + chord.duration
            measure.marks.append((end, Mark(0.0, MarkKind.PAUSE)))

    def _read_slurs(self, element: Element) -> bool:
        """Every note under a slur is joined to the next one, except the last."""
        voice = element.findtext("voice", "")
        for slur in element.findall("notations/slur"):
            number = slur.get("number", "1")
            if slur.get("type") == "stop":
                self._open_slurs.pop(number, None)
            elif slur.get("type") == "start":
                self._open_slurs[number] = voice
        return voice in self._open_slurs.values()

    def _read_slides(self, chord: Chord) -> None:
        for name in ("glissando", "slide"):
            for slide in chord.element.findall(f"notations/{name}"):
                key = name + slide.get("number", "1")
                if slide.get("type") == "start":
                    self._open_slides[key] = chord
                    continue
                start = self._open_slides.pop(key, None)
                if start is not None:
                    _join_slide(start, chord)

    def _read_staff(self, element: Element) -> int:
        return self._first_staff + max(0, int(read_number(element, "staff", "1")) - 1)

    def _read_direction(self, element: Element, measure: LabelledMeasure) -> None:
        delay = read_number(element, "offset", "0") / self._divisions
        offset = max(Fraction(0), self._cursor + delay)
        self._directions.read(element, offset, self._read_staff(element), measure)

    def _read_barline(self, element: Element, measure: LabelledMeasure) -> None:
        signs: list[NavigationKind] = [
            kind for name, kind in JUMP_SIGNS.items() if element.find(name) is not None
        ]
        measure.navigation |= frozenset(signs)
        ending = element.find("ending")
        if ending is not None and ending.get("type") == "start":
            numbers = ending.get("number", "").replace(",", " ").split()
            self._active_endings = frozenset(int(number) for number in numbers if number.isdecimal())
        measure.passes = measure.passes or self._active_endings
        if ending is not None and ending.get("type") in ("stop", "discontinue"):
            self._active_endings = frozenset()

        repeat = element.find("repeat")
        if repeat is None:
            return
        if repeat.get("direction") == "forward":
            measure.starts_repeat = True
            return
        measure.ends_repeat = True
        times = repeat.get("times", "2")
        measure.repeat_times = min(int(times), MAX_REPEAT_TIMES) if times.isdecimal() else 2


def _join_slide(start: Chord, end: Chord) -> None:
    """The highest note slides to the highest one, and so on down the chords."""
    firsts: list[NoteHead] = _from_the_top(start)
    for first, second in zip(firsts, _from_the_top(end)):
        first.slides_to = second


def _from_the_top(chord: Chord) -> list[NoteHead]:
    ordered = sorted(chord.notes, key=lambda note: note.pitch.midi_pitch, reverse=True)
    return [note.head for note in ordered]
