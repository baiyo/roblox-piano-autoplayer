#stellovate

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from xml.etree.ElementTree import Element

from roblox_piano.recognition.loudness import QUIETEST, dynamic_marks
from roblox_piano.recognition.navigation_finder import interpret_navigation
from roblox_piano.recognition.notation import Mark, MarkKind, Measure, NavigationKind
from roblox_piano.recognition.tempo_curve import TEMPO_KINDS
from roblox_piano.recognition.text_marks import TextLine, interpret_text
from roblox_piano.score.musicxml_notes import NO_BOX, TYPE_QUARTERS

WEDGE_KINDS = {
    "crescendo": MarkKind.LOUDER,
    "diminuendo": MarkKind.SOFTER,
    "stop": MarkKind.LOUDNESS_CHANGE_END,
}
PEDAL_KINDS = {
    "start": (MarkKind.PEDAL_DOWN,),
    "stop": (MarkKind.PEDAL_UP,),
    "change": (MarkKind.PEDAL_UP, MarkKind.PEDAL_DOWN),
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


@dataclass(frozen=True)
class PlacedLoudness:
    offset: Fraction
    staff: int
    kind: MarkKind
    loudness: int | None = None
    wedge: str = ""


class DirectionReader:
    """Read the words and signs around the notes of one instrument."""

    def __init__(self) -> None:
        self._loudness_marks: list[PlacedLoudness] = []
        self._open_wedges: dict[tuple[int, str], Sequence[int]] = {}

    def begin_measure(self) -> None:
        self._loudness_marks = []

    def read(self, element: Element, offset: Fraction, staff: int, measure: Measure) -> None:
        quarter_bpm = _read_quarter_bpm(element)
        if quarter_bpm is not None:
            measure.marks.append((offset, Mark(0.0, MarkKind.TEMPO, quarter_bpm)))
        measure.navigation |= _read_navigation(element)
        for words in element.findall("direction-type/words"):
            mark = interpret_text(TextLine(words.text or "", NO_BOX))
            if mark is not None and not (quarter_bpm is not None and mark.kind in TEMPO_KINDS):
                measure.marks.append((offset, mark))
        for pedal in element.findall("direction-type/pedal"):
            for kind in PEDAL_KINDS.get(pedal.get("type", ""), ()):
                measure.marks.append((offset, Mark(0.0, kind)))
        for dynamics in element.findall("direction-type/dynamics"):
            self.read_dynamics(dynamics, offset, staff)
        for wedge in element.findall("direction-type/wedge"):
            self._read_wedge(wedge, offset, staff)

    def read_dynamics(self, dynamics: Element, offset: Fraction, staff: int) -> None:
        for symbol in dynamics:
            text = (symbol.text or "").strip() if symbol.tag == "other-dynamics" else symbol.tag
            for kind, loudness in dynamic_marks(text):
                self._loudness_marks.append(PlacedLoudness(offset, staff, kind, loudness))

    def place_loudness_marks(self, measure: Measure, part_staves: Sequence[int]) -> None:
        """Marks on one staff are for the whole part, unless another staff has its own in that bar.

        A hairpin stops on the staves it started on.
        """
        is_shared = len({placed.staff for placed in self._loudness_marks}) == 1
        for placed in self._loudness_marks:
            staves: Sequence[int] = part_staves if is_shared else (placed.staff,)
            hairpin = (placed.staff, placed.wedge)
            if placed.kind is MarkKind.LOUDNESS_CHANGE_END:
                staves = self._open_wedges.pop(hairpin, staves)
            elif placed.wedge:
                self._open_wedges[hairpin] = staves
            for staff in staves:
                mark = Mark(0.0, placed.kind, staff=staff, loudness=placed.loudness)
                measure.marks.append((placed.offset, mark))

    def _read_wedge(self, wedge: Element, offset: Fraction, staff: int) -> None:
        kind = WEDGE_KINDS.get(wedge.get("type", ""))
        if kind is None:
            return
        number = wedge.get("number", "1")
        if wedge.get("niente") == "yes":
            silence = PlacedLoudness(offset, staff, MarkKind.DYNAMIC, QUIETEST)
            self._loudness_marks.append(silence)
        self._loudness_marks.append(PlacedLoudness(offset, staff, kind, wedge=number))


def _read_quarter_bpm(element: Element) -> float | None:
    sound = element if element.tag == "sound" else element.find("sound")
    if sound is not None and sound.get("tempo"):
        return _validate_bpm(sound.get("tempo", ""), Fraction(1))
    metronome = element.find("direction-type/metronome")
    if metronome is None:
        return None
    beat_unit = TYPE_QUARTERS.get(metronome.findtext("beat-unit", ""))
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
    named = [name for name in JUMP_SOUNDS if sound is not None and sound.get(name) is not None]
    if sound is not None and named:
        jumps = frozenset(JUMP_SOUNDS[name] for name in named if sound.get(name) != "no")
        if jumps:
            return jumps
    signs = {
        kind for name, kind in JUMP_SIGNS.items() if element.find(f"direction-type/{name}") is not None
    }
    words = "".join(item.text or "" for item in element.findall("direction-type/words"))
    written = interpret_navigation(TextLine(words, NO_BOX)) if not named else None
    if written is not None:
        return frozenset({written.kind})
    return frozenset(signs)
