#stellovate

from __future__ import annotations

import math
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from fractions import Fraction
from pathlib import Path
from xml.etree.ElementTree import Element, ParseError, TreeBuilder
from xml.parsers import expat

from roblox_piano.recognition.loudness import WrittenLoudness, dynamic_marks
from roblox_piano.recognition.notation import Mark, MarkKind, NavigationKind
from roblox_piano.recognition.playing_order import playing_order
from roblox_piano.recognition.tempo_curve import DEFAULT_BPM, find_opening_bpm, played_tempo
from roblox_piano.recognition.written_line import TimedMark, WrittenBar, line_of_each_bar
from roblox_piano.score.model import Note, Score

MAX_XML_BYTES = 64 * 1024 * 1024
MAX_ARCHIVE_ENTRIES = 1000
MAX_REPEAT_TIMES = 8
MAX_NUMBER = 1_000_000
GRACE_NOTE_BEATS = Fraction(1, 8)
MAX_DENOMINATOR = 10_080

STEP_SEMITONES = {
    "C": 0,
    "D": 2,
    "E": 4,
    "F": 5,
    "G": 7,
    "A": 9,
    "B": 11,
}

WEDGE_KINDS = {
    "crescendo": MarkKind.LOUDER,
    "diminuendo": MarkKind.SOFTER,
    "stop": MarkKind.LOUDNESS_CHANGE_END,
}
JUMP_SOUNDS = {
    "segno": NavigationKind.SEGNO,
    "coda": NavigationKind.CODA,
    "tocoda": NavigationKind.TO_CODA,
    "dalsegno": NavigationKind.DAL_SEGNO,
    "dacapo": NavigationKind.DA_CAPO,
    "fine": NavigationKind.FINE,
}
JUMP_SIGNS = {"segno": NavigationKind.SEGNO, "coda": NavigationKind.CODA}

BEAT_UNIT_QUARTERS = {
    "whole": Fraction(4),
    "half": Fraction(2),
    "quarter": Fraction(1),
    "eighth": Fraction(1, 2),
    "16th": Fraction(1, 4),
    "32nd": Fraction(1, 8),
}


class MusicXmlError(ValueError):
    pass


@dataclass(frozen=True)
class PlacedNote:
    offset: Fraction
    midi_pitch: int
    duration: Fraction
    staff: int
    part: int
    tie_start: bool
    tie_stop: bool


@dataclass(frozen=True)
class PlacedLoudness:
    offset: Fraction
    staff: int
    kind: MarkKind
    loudness: int | None = None
    wedge: str = ""


@dataclass
class Measure:
    label: str
    length: Fraction = Fraction(0)
    nominal_length: Fraction | None = None
    may_be_short: bool = False
    notes: list[PlacedNote] = field(default_factory=list)
    marks: list[TimedMark] = field(default_factory=list)
    starts_repeat: bool = False
    ends_repeat: bool = False
    repeat_times: int = 2
    passes: frozenset[int] = frozenset()
    navigation: frozenset[NavigationKind] = frozenset()


@dataclass
class SoundingNote:
    start: Fraction
    midi_pitch: int
    end: Fraction
    staff: int
    loudness: int


def read_musicxml(path: Path) -> Score:
    """Read a .musicxml, .xml or .mxl file."""
    root = _parse_xml(_read_document(path))
    if root.tag != "score-partwise":
        raise MusicXmlError(f"{path.name} is not a part-by-part MusicXML score.")
    measures = _read_measures(root)
    if not any(measure.notes for measure in measures):
        raise MusicXmlError(f"No notes were found in {path.name}.")
    return _assemble_score(_read_title(root) or path.stem, measures)


def _read_document(path: Path) -> bytes:
    try:
        if zipfile.is_zipfile(path):
            return _read_archive(path)
        if path.stat().st_size > MAX_XML_BYTES:
            raise MusicXmlError(f"{path.name} is too large.")
        return path.read_bytes()
    except (OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError) as error:
        raise MusicXmlError(f"Could not read {path.name}: {error}") from error


def _read_archive(path: Path) -> bytes:
    with zipfile.ZipFile(path) as archive:
        if len(archive.infolist()) > MAX_ARCHIVE_ENTRIES:
            raise MusicXmlError(f"{path.name} contains too many files.")
        container = _parse_xml(_read_archive_entry(archive, "META-INF/container.xml"))
        for element in container.iter():
            if _local_name(element) != "rootfile":
                continue
            media_type = element.get("media-type", "application/vnd.recordare.musicxml+xml")
            if "musicxml" in media_type:
                return _read_archive_entry(archive, element.get("full-path", ""))
    raise MusicXmlError(f"{path.name} does not contain a MusicXML score.")


def _read_archive_entry(archive: zipfile.ZipFile, name: str) -> bytes:
    try:
        with archive.open(name) as entry:
            content = entry.read(MAX_XML_BYTES + 1)
    except KeyError as error:
        raise MusicXmlError(f"The archive has no file named {name!r}.") from error
    if len(content) > MAX_XML_BYTES:
        raise MusicXmlError("The MusicXML inside the archive is too large.")
    return content


def _parse_xml(content: bytes) -> Element:
    builder = TreeBuilder()
    parser = expat.ParserCreate()
    parser.buffer_text = True
    parser.StartElementHandler = builder.start
    parser.EndElementHandler = builder.end
    parser.CharacterDataHandler = builder.data
    parser.EntityDeclHandler = _reject_entity
    try:
        parser.Parse(content, True)
        return builder.close()
    except (expat.ExpatError, ParseError, ValueError, AssertionError) as error:
        raise MusicXmlError(f"The MusicXML is not valid: {error}") from error


def _reject_entity(*_declaration: object) -> None:
    raise MusicXmlError("custom XML entities are not allowed.")


def _local_name(element: Element) -> str:
    return element.tag.rpartition("}")[2]


def _read_title(root: Element) -> str:
    title = root.findtext("work/work-title") or root.findtext("movement-title") or ""
    return title.strip()


def _read_measures(root: Element) -> list[Measure]:
    measures: list[Measure] = []
    staff_offset = 0
    for part_index, part in enumerate(root.findall("part")):
        reader = PartReader(part_index, staff_offset)
        for index, element in enumerate(part.findall("measure")):
            if index == len(measures):
                measures.append(Measure(label=element.get("number") or str(index + 1)))
            reader.read_measure(element, measures[index])
        staff_offset += reader.staff_count
    return measures


class PartReader:
    def __init__(self, part_index: int, staff_offset: int) -> None:
        self.part_index = part_index
        self.staff_offset = staff_offset
        self.staff_count = 1
        self.divisions = Fraction(1)
        self.nominal_length: Fraction | None = None
        self.active_endings: frozenset[int] = frozenset()
        self.cursor = Fraction(0)
        self.chord_start = Fraction(0)
        self.grace_chords: list[list[tuple[int, int]]] = []
        self.loudness_marks: list[PlacedLoudness] = []
        self.open_wedges: dict[tuple[int, str], Sequence[int]] = {}

    def read_measure(self, element: Element, measure: Measure) -> None:
        self.cursor = Fraction(0)
        self.chord_start = Fraction(0)
        self.grace_chords = []
        self.loudness_marks = []
        measure.may_be_short = measure.may_be_short or element.get("implicit") == "yes"
        for child in element:
            if child.tag == "attributes":
                self._read_attributes(child)
            elif child.tag == "note":
                self._read_note(child, measure)
            elif child.tag == "backup":
                self._place_grace_notes(measure)
                self.cursor = max(Fraction(0), self.cursor - self._read_duration(child))
            elif child.tag == "forward":
                self._place_grace_notes(measure)
                self.cursor += self._read_duration(child)
            elif child.tag in ("direction", "sound"):
                self._read_direction(child, measure)
            elif child.tag == "barline":
                self._read_barline(child, measure)
            measure.length = max(measure.length, self.cursor)
        self._place_grace_notes(measure)
        self._place_loudness_marks(measure)
        measure.nominal_length = measure.nominal_length or self.nominal_length

    def _read_attributes(self, element: Element) -> None:
        if element.find("divisions") is not None:
            self.divisions = _read_number(element, "divisions")
            if self.divisions <= 0:
                raise MusicXmlError("The MusicXML has an invalid note length unit.")
        if element.find("staves") is not None:
            self.staff_count = max(self.staff_count, int(_read_number(element, "staves")))
        beats = element.findtext("time/beats", "")
        beat_type = element.findtext("time/beat-type", "")
        if beats.isdecimal() and beat_type.isdecimal() and int(beat_type) > 0:
            self.nominal_length = Fraction(int(beats) * 4, int(beat_type))

    def _read_duration(self, element: Element) -> Fraction:
        return _read_number(element, "duration") / self.divisions

    def _read_note(self, element: Element, measure: Measure) -> None:
        pitch = _read_pitch(element)
        staff = self._read_staff(element)
        is_chord_member = element.find("chord") is not None

        if element.find("grace") is not None:
            self._collect_grace_note(pitch, staff, is_chord_member)
            return

        duration = self._read_duration(element)
        if not is_chord_member:
            self._place_grace_notes(measure)
            self.chord_start = self.cursor
            self.cursor += duration
        for dynamics in element.findall("notations/dynamics"):
            self._read_dynamics(dynamics, self.chord_start, staff)
        if pitch is None or duration == 0 or element.find("cue") is not None:
            return

        tie_types = {tie.get("type") for tie in element.findall("tie")}
        tie_types |= {tie.get("type") for tie in element.findall("notations/tied")}
        measure.notes.append(
            PlacedNote(
                offset=self.chord_start,
                midi_pitch=pitch,
                duration=duration,
                staff=staff,
                part=self.part_index,
                tie_start="start" in tie_types,
                tie_stop="stop" in tie_types,
            )
        )

    def _collect_grace_note(self, pitch: int | None, staff: int, is_chord_member: bool) -> None:
        if pitch is None:
            return
        if is_chord_member and self.grace_chords:
            self.grace_chords[-1].append((pitch, staff))
            return
        self.grace_chords.append([(pitch, staff)])

    def _place_grace_notes(self, measure: Measure) -> None:
        offset = self.cursor - GRACE_NOTE_BEATS * len(self.grace_chords)
        for chord in self.grace_chords:
            for pitch, staff in chord:
                measure.notes.append(
                    PlacedNote(
                        offset=offset,
                        midi_pitch=pitch,
                        duration=GRACE_NOTE_BEATS,
                        staff=staff,
                        part=self.part_index,
                        tie_start=False,
                        tie_stop=False,
                    )
                )
            offset += GRACE_NOTE_BEATS
        self.grace_chords = []

    def _read_staff(self, element: Element) -> int:
        return self.staff_offset + max(0, int(_read_number(element, "staff", "1")) - 1)

    def _read_direction(self, element: Element, measure: Measure) -> None:
        delay = _read_number(element, "offset", "0") / self.divisions
        offset = max(Fraction(0), self.cursor + delay)
        quarter_bpm = _read_quarter_bpm(element)
        if quarter_bpm is not None:
            measure.marks.append((offset, Mark(0.0, MarkKind.TEMPO, quarter_bpm)))
        measure.navigation |= _read_navigation(element)
        staff = self._read_staff(element)
        for dynamics in element.findall("direction-type/dynamics"):
            self._read_dynamics(dynamics, offset, staff)
        for wedge in element.findall("direction-type/wedge"):
            kind = WEDGE_KINDS.get(wedge.get("type", ""))
            if kind is not None:
                number = wedge.get("number", "1")
                self.loudness_marks.append(PlacedLoudness(offset, staff, kind, wedge=number))

    def _read_dynamics(self, dynamics: Element, offset: Fraction, staff: int) -> None:
        for symbol in dynamics:
            for kind, loudness in dynamic_marks(symbol.tag):
                self.loudness_marks.append(PlacedLoudness(offset, staff, kind, loudness))

    def _place_loudness_marks(self, measure: Measure) -> None:
        """Marks on one staff are for the whole part, unless another staff has its own in that bar.

        A hairpin stops on the staves it started on.
        """
        is_shared = len({placed.staff for placed in self.loudness_marks}) == 1
        whole_part = range(self.staff_offset, self.staff_offset + self.staff_count)
        for placed in self.loudness_marks:
            staves: Sequence[int] = whole_part if is_shared else (placed.staff,)
            hairpin = (placed.staff, placed.wedge)
            if placed.kind is MarkKind.LOUDNESS_CHANGE_END:
                staves = self.open_wedges.pop(hairpin, staves)
            elif placed.wedge:
                self.open_wedges[hairpin] = staves
            for staff in staves:
                mark = Mark(0.0, placed.kind, staff=staff, loudness=placed.loudness)
                measure.marks.append((placed.offset, mark))

    def _read_barline(self, element: Element, measure: Measure) -> None:
        ending = element.find("ending")
        if ending is not None and ending.get("type") == "start":
            numbers = ending.get("number", "").replace(",", " ").split()
            self.active_endings = frozenset(int(number) for number in numbers if number.isdecimal())
        measure.passes = measure.passes or self.active_endings
        if ending is not None and ending.get("type") in ("stop", "discontinue"):
            self.active_endings = frozenset()

        repeat = element.find("repeat")
        if repeat is None:
            return
        if repeat.get("direction") == "forward":
            measure.starts_repeat = True
            return
        measure.ends_repeat = True
        times = repeat.get("times", "2")
        measure.repeat_times = min(int(times), MAX_REPEAT_TIMES) if times.isdecimal() else 2


def _read_number(element: Element, path: str, default: str = "") -> Fraction:
    text = element.findtext(path, default)
    try:
        value = float(text)
    except ValueError as error:
        raise MusicXmlError(f"The MusicXML has an invalid {path}: {text[:40]!r}.") from error
    if not math.isfinite(value) or abs(value) > MAX_NUMBER:
        raise MusicXmlError(f"The MusicXML has an out-of-range {path}: {text[:40]!r}.")
    if value < 0 and path != "offset" and path != "alter":
        raise MusicXmlError(f"The MusicXML has a negative {path}.")
    return Fraction(value).limit_denominator(MAX_DENOMINATOR)


def _read_pitch(note: Element) -> int | None:
    pitch = note.find("pitch")
    if pitch is None:
        return None
    step = pitch.findtext("step", "")
    if step not in STEP_SEMITONES:
        raise MusicXmlError(f"The MusicXML has an invalid note name: {step[:40]!r}.")
    alter = round(_read_number(pitch, "alter", "0"))
    octave = int(_read_number(pitch, "octave"))
    midi_pitch = (octave + 1) * 12 + STEP_SEMITONES[step] + alter
    if not 0 <= midi_pitch <= 127:
        raise MusicXmlError(f"The MusicXML has a note outside the playable range: {step}{octave}.")
    return midi_pitch


def _read_quarter_bpm(element: Element) -> float | None:
    sound = element if element.tag == "sound" else element.find("sound")
    if sound is not None and sound.get("tempo"):
        return _validate_bpm(sound.get("tempo", ""), Fraction(1))
    metronome = element.find("direction-type/metronome")
    if metronome is None:
        return None
    beat_unit = BEAT_UNIT_QUARTERS.get(metronome.findtext("beat-unit", ""))
    if beat_unit is None:
        return None
    if metronome.find("beat-unit-dot") is not None:
        beat_unit *= Fraction(3, 2)
    return _validate_bpm(metronome.findtext("per-minute", ""), beat_unit)


def _validate_bpm(text: str, beat_unit: Fraction) -> float | None:
    try:
        quarter_bpm = float(text) * float(beat_unit)
    except ValueError:
        return None
    return quarter_bpm if 1 <= quarter_bpm <= 1000 else None


def _read_navigation(element: Element) -> frozenset[NavigationKind]:
    sound = element if element.tag == "sound" else element.find("sound")
    if sound is not None:
        jumps = frozenset(kind for name, kind in JUMP_SOUNDS.items() if sound.get(name, "no") != "no")
        if jumps:
            return jumps
    return frozenset(
        kind for name, kind in JUMP_SIGNS.items() if element.find(f"direction-type/{name}") is not None
    )


def _assemble_score(title: str, measures: list[Measure]) -> Score:
    order = playing_order(measures)
    bars = [WrittenBar(measure.length, measure.marks) for measure in measures]
    lines = line_of_each_bar(order, bars)
    loudness = WrittenLoudness(lines)
    measure_starts: list[float] = []
    sounding: list[SoundingNote] = []
    open_ties: dict[tuple[int, int], SoundingNote] = {}
    measure_start = Fraction(0)

    for index in order:
        measure_starts.append(float(measure_start))
        for note in sorted(measures[index].notes, key=lambda placed: placed.offset):
            level = loudness.level_at(index, note.offset, note.staff, False)
            _add_note(note, level, measure_start, sounding, open_ties)
        measure_start += measures[index].length

    warnings = _find_length_warnings(measures)
    opening_bpm = find_opening_bpm(order, bars)
    if opening_bpm is None:
        opening_bpm = DEFAULT_BPM
        warnings.append(f"No tempo was found, so {DEFAULT_BPM:g} beats per minute is used.")

    return Score(
        title=title,
        notes=_merge_unisons(sounding),
        tempo_changes=tuple(played_tempo(order, bars, lines, opening_bpm)),
        measure_starts=tuple(measure_starts),
        warnings=tuple(warnings),
    )


def _add_note(
    note: PlacedNote,
    loudness: int,
    measure_start: Fraction,
    sounding: list[SoundingNote],
    open_ties: dict[tuple[int, int], SoundingNote],
) -> None:
    start = max(Fraction(0), measure_start + note.offset)
    end = start + note.duration
    tie_key = (note.part, note.midi_pitch)
    tied_from = open_ties.get(tie_key)
    if note.tie_stop and tied_from is not None and tied_from.end == start:
        del open_ties[tie_key]
        tied_from.end = end
        current = tied_from
    else:
        current = SoundingNote(start, note.midi_pitch, end, note.staff, loudness)
        sounding.append(current)
    if note.tie_start:
        open_ties[tie_key] = current


def _merge_unisons(sounding: list[SoundingNote]) -> tuple[Note, ...]:
    merged: dict[tuple[Fraction, int], SoundingNote] = {}
    for note in sounding:
        key = (note.start, note.midi_pitch)
        existing = merged.get(key)
        if existing is None:
            merged[key] = note
            continue
        longer = note if note.end > existing.end else existing
        merged[key] = replace(longer, loudness=max(note.loudness, existing.loudness))
    return tuple(
        sorted(
            Note(
                start_beat=float(note.start),
                midi_pitch=note.midi_pitch,
                duration_beats=float(note.end - note.start),
                staff=note.staff,
                loudness=note.loudness,
            )
            for note in merged.values()
        )
    )


def _find_length_warnings(measures: list[Measure]) -> list[str]:
    warnings: list[str] = []
    for index, measure in enumerate(measures):
        if measure.nominal_length is None or measure.length == measure.nominal_length:
            continue
        is_edge = index in (0, len(measures) - 1)
        if measure.length < measure.nominal_length and (is_edge or measure.may_be_short):
            continue
        warnings.append(
            f"Measure {measure.label} has {float(measure.length):g} beats "
            f"instead of {float(measure.nominal_length):g}, so it may be misread."
        )
    return warnings
