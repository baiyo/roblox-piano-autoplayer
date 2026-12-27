#stellovate

from __future__ import annotations

from roblox_piano.recognition.bar_sign_finder import BarSignFinder
from roblox_piano.recognition.barline_finder import BarlineFinder
from roblox_piano.recognition.dot_counter import DotCounter
from roblox_piano.recognition.expression_finder import ExpressionFinder
from roblox_piano.recognition.grace_slash_finder import GraceSlashFinder
from roblox_piano.recognition.head_finder import HeadFinder
from roblox_piano.recognition.loose_digits import read_loose_digits
from roblox_piano.recognition.navigation_finder import (
    find_navigation_signs,
    interpret_navigation,
    join_words_and_signs,
)
from roblox_piano.recognition.notation import SystemNotation
from roblox_piano.recognition.note_event_finder import NoteEventFinder
from roblox_piano.recognition.octave_shift_finder import OctaveShiftFinder
from roblox_piano.recognition.page_shapes import PageShapes, Shape
from roblox_piano.recognition.rest_finder import RestFinder
from roblox_piano.recognition.shared_dots import drop_borrowed_dots
from roblox_piano.recognition.signature_finder import SignatureFinder
from roblox_piano.recognition.staves import System
from roblox_piano.recognition.stem_finder import StemFinder
from roblox_piano.recognition.system_shapes import SystemLimits, SystemShapes
from roblox_piano.recognition.text_marks import (
    find_metronome_marks,
    interpret_text,
    read_text_lines,
)
from roblox_piano.recognition.tie_finder import TieFinder
from roblox_piano.recognition.tremolo_finder import TremoloFinder
from roblox_piano.recognition.tuplet_finder import TupletFinder

PERCUSSION_WARNING = "a staff without pitches is not played"


class SymbolFinder:
    def __init__(self, page: PageShapes, system: System, limits: SystemLimits) -> None:
        self._page = SystemShapes(page, system, limits)

    def find(self) -> SystemNotation:
        staves = self._page.system.staves
        notation = SystemNotation(
            len(staves),
            self._page.space,
            min(staff.x0 for staff in staves),
            max(staff.x1 for staff in staves),
        )
        metronomes = find_metronome_marks(self._own_unused_shapes(), self._page.space)
        notation.marks.extend(item.mark for item in metronomes)
        self._page.drop_glyphs_inside([item.region for item in metronomes])
        signatures = SignatureFinder(self._page)
        notation.clefs = signatures.find_clefs()
        if any(clef.is_percussion for clef in notation.clefs):
            notation.warnings.append(PERCUSSION_WARNING)
        notation.time_signatures = signatures.find_time_signatures()
        head_finder = HeadFinder(self._page)
        heads = head_finder.find_heads()
        barline_finder = BarlineFinder(self._page)
        notation.barlines = barline_finder.find_barlines(heads)
        stem_finder = StemFinder(self._page)
        stems = stem_finder.find_stems(heads, notation.barlines)
        beams = stem_finder.find_beams(stems)
        notation.accidentals = head_finder.find_accidentals(heads, notation.warnings)
        dots = DotCounter(self._page, stems)
        events = NoteEventFinder(self._page, dots).find(heads, stems, beams, notation.warnings)
        events = drop_borrowed_dots(events)
        events.extend(RestFinder(self._page, dots).find())
        notation.events = sorted(events, key=lambda event: (event.x, event.staff))
        GraceSlashFinder(self._page).find(notation.events)
        tremolo_finder = TremoloFinder(self._page)
        tremolo_finder.find_repeated_notes(notation.events, stems)
        notation.tremolos = tremolo_finder.find(notation.events, stems)
        for tremolo in notation.tremolos:
            for event in (tremolo.first, tremolo.second):
                index = next(i for i, item in enumerate(notation.events) if item.heads == event.heads)
                notation.events[index] = event
        TieFinder(self._page).attach(heads, notation)
        digits = read_loose_digits(self._page)
        notation.tuplets = TupletFinder(self._page).find(digits, beams, stems, notation.events)
        own_digits = [item for item in digits if self._page.is_own(item[0])]
        notation.octave_shifts = OctaveShiftFinder(self._page).find(digits)
        notation.voltas = barline_finder.find_voltas(own_digits, notation.barlines)
        bar_signs = BarSignFinder(self._page, notation)
        notation.bar_repeats = bar_signs.find_bar_repeats()
        notation.long_rests = bar_signs.find_long_rests(digits)
        self._find_expression(notation)
        self._read_text(notation, metronomes_present=bool(metronomes))
        return notation

    def _own_unused_shapes(self) -> list[Shape]:
        return [
            shape
            for shape in self._page.shapes
            if not self._page.is_used(shape) and self._page.is_own(shape.box)
        ]

    def _find_expression(self, notation: SystemNotation) -> None:
        finder = ExpressionFinder(
            self._own_unused_shapes(),
            [segment for segment in self._page.segments if self._page.is_own(segment.box)],
            self._page.system,
            notation,
            [ring for ring in self._page.rings if self._page.is_own(ring)],
        )
        for shape in finder.find():
            self._page.use(shape)

    def _read_text(self, notation: SystemNotation, metronomes_present: bool) -> None:
        space = self._page.space
        unused = [shape for shape in self._page.shapes if not self._page.is_used(shape)]
        signs = find_navigation_signs(unused, self._page.system.top, space)
        for shape, _ in signs:
            self._page.use(shape)
        lines = read_text_lines(self._own_unused_shapes(), space)
        words = [word for line in lines if (word := interpret_navigation(line)) is not None]
        notation.navigation = join_words_and_signs(words, [sign for _, sign in signs], space)
        for line in lines:
            mark = interpret_text(line)
            if mark is None or (mark.quarter_bpm is not None and metronomes_present):
                continue
            if mark.quarter_bpm is not None:
                notation.warnings.append(
                    f"tempo word {line.text!r} was estimated as {mark.quarter_bpm:g} BPM"
                )
            notation.marks.append(mark)
