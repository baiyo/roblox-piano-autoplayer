#stellovate

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from fractions import Fraction

from roblox_piano.recognition.expression_finder import ExpressionFinder
from roblox_piano.recognition.geometry import Box, polygon_area, row_crossings
from roblox_piano.recognition.glyph_classifier import (
    GlyphMatch,
    classify_character,
    classify_music_glyph,
    classify_thin_character,
)
from roblox_piano.recognition.notation import (
    Accidental,
    Barline,
    Clef,
    Event,
    NoteHead,
    OctaveShift,
    StemDirection,
    SystemNotation,
    TimeSignature,
    Tremolo,
    Tuplet,
    Volta,
)
from roblox_piano.recognition.page_shapes import PageShapes, Shape
from roblox_piano.recognition.staves import RuledLines, System, collect_ruled_lines
from roblox_piano.recognition.text_marks import (
    find_metronome_marks,
    interpret_text,
    read_text_lines,
)

HEAD_DURATIONS = {
    "noteheadDoubleWhole": Fraction(8),
    "noteheadWhole": Fraction(4),
    "noteheadHalf": Fraction(2),
    "noteheadBlack": Fraction(1),
}
REST_DURATIONS = {
    "restQuarter": Fraction(1),
    "rest8th": Fraction(1, 2),
    "rest16th": Fraction(1, 4),
    "rest32nd": Fraction(1, 8),
    "rest64th": Fraction(1, 16),
}
FLAG_LEVELS = {"flag8th": 1, "flag16th": 2, "flag32nd": 3, "flag64th": 4}
ALTERATIONS = {
    "accidentalFlat": -1,
    "accidentalNatural": 0,
    "accidentalSharp": 1,
    "accidentalDoubleSharp": 2,
    "accidentalDoubleFlat": -2,
}
CLEF_REFERENCE_STEPS = {"gClef": 32, "fClef": 24, "cClef": 28}
GRACE_SCALE = 0.82
BEAMED_UNITS = (1, 2, 4, 8, 16)
LETTER_CONFIDENCE = 0.88
DISPLACED_REST_CONFIDENCE = 0.8
DIGIT_NAME = re.compile(r"^(?:timeSig|tuplet)(\d)$")


@dataclass(frozen=True)
class Glyph:
    shape: Shape
    match: GlyphMatch

    @property
    def box(self) -> Box:
        return self.shape.box

    @property
    def name(self) -> str:
        return self.match.name


@dataclass(frozen=True)
class Stem:
    line: Box
    heads: tuple[NoteHead, ...]
    direction: StemDirection

    @property
    def x(self) -> float:
        return self.line.center_x

    @property
    def free_end(self) -> float:
        return self.line.y0 if self.direction is StemDirection.UP else self.line.y1


@dataclass(frozen=True)
class SystemLimits:
    top: float
    bottom: float
    reach_top: float
    reach_bottom: float


class SymbolFinder:
    def __init__(self, page: PageShapes, system: System, limits: SystemLimits) -> None:
        self._system = system
        self._space = system.space
        self._shapes = [
            shape
            for shape in page.shapes
            if limits.reach_top <= shape.box.center_y <= limits.reach_bottom
        ]
        self._limits = limits
        self._segments = [
            segment
            for segment in page.segments
            if limits.reach_top <= segment.box.center_y <= limits.reach_bottom
        ]
        self._lines = self._local_lines(collect_ruled_lines(page, self._space))
        self._used: set[int] = set()
        self._stems: list[Stem] = []
        self._glyphs = self._classify_glyphs()

    def find(self) -> SystemNotation:
        staves = self._system.staves
        notation = SystemNotation(
            len(staves),
            self._space,
            min(staff.x0 for staff in staves),
            max(staff.x1 for staff in staves),
        )
        own_shapes = [shape for shape in self._shapes if self._is_own(shape.box)]
        metronomes = find_metronome_marks(own_shapes, self._space)
        notation.marks.extend(item.mark for item in metronomes)
        self._glyphs = [
            glyph
            for glyph in self._glyphs
            if not any(item.region.contains(glyph.box) for item in metronomes)
        ]
        notation.clefs = self._find_clefs()
        notation.time_signatures = self._find_time_signatures()
        heads = self._find_heads()
        notation.barlines = self._find_barlines(heads)
        stems = self._find_stems(heads, notation.barlines)
        self._stems = stems
        beams = self._find_beams(stems)
        notation.accidentals = self._find_accidentals(heads)
        notation.events = self._note_events(heads, stems, beams, notation.warnings)
        notation.events.extend(self._rest_events(stems, beams))
        notation.events.sort(key=lambda event: (event.x, event.staff))
        notation.tremolos = self._find_tremolos(notation.events, stems)
        for tremolo in notation.tremolos:
            for event in (tremolo.first, tremolo.second):
                index = next(i for i, item in enumerate(notation.events) if item.heads == event.heads)
                notation.events[index] = event
        self._attach_ties(heads, notation)
        digits = self._loose_digits()
        notation.tuplets = self._find_tuplets(digits, beams, stems, notation.events)
        own_digits = [item for item in digits if self._is_own(item[0])]
        notation.octave_shifts = self._find_octave_shifts(digits)
        notation.voltas = self._find_voltas(own_digits, notation.barlines)
        self._find_expression(notation)
        self._read_text(notation, metronomes_present=bool(metronomes))
        return notation

    def _find_expression(self, notation: SystemNotation) -> None:
        finder = ExpressionFinder(
            [shape for shape in self._shapes if id(shape) not in self._used and self._is_own(shape.box)],
            [segment for segment in self._segments if self._is_own(segment.box)],
            self._system,
            notation,
        )
        finder.find()
        self._used.update(finder.used)

    def _local_lines(self, lines: RuledLines) -> RuledLines:
        top, bottom = self._limits.reach_top, self._limits.reach_bottom
        return RuledLines(
            tuple(line for line in lines.horizontal if top <= line.center_y <= bottom),
            tuple(line for line in lines.vertical if top <= line.center_y <= bottom),
        )

    def _is_own(self, box: Box) -> bool:
        return self._limits.top <= box.center_y < self._limits.bottom

    def _classify_glyphs(self) -> list[Glyph]:
        glyphs: list[Glyph] = []
        for shape in self._shapes:
            match = classify_music_glyph(shape, self._space)
            if match is None:
                continue
            is_letter = shape.character is not None and shape.character.isascii() and shape.character.isalpha()
            if is_letter and match.confidence < LETTER_CONFIDENCE:
                continue
            glyphs.append(Glyph(shape, match))
        return glyphs

    def _use(self, shape: Shape) -> None:
        self._used.add(id(shape))

    def _nearest_staff(self, y: float) -> int:
        return min(
            range(len(self._system.staves)),
            key=lambda index: abs(
                y - (self._system.staves[index].top + self._system.staves[index].bottom) / 2
            ),
        )

    def _staff_containing(self, y: float, margin: float = 0.0) -> int | None:
        for index, staff in enumerate(self._system.staves):
            if staff.top - margin * self._space <= y <= staff.bottom + margin * self._space:
                return index
        return None

    def _find_clefs(self) -> list[Clef]:
        clefs: list[Clef] = []
        for glyph in self._glyphs:
            step = CLEF_REFERENCE_STEPS.get(glyph.name)
            index = self._staff_containing(glyph.box.center_y, 0.5)
            if step is None or index is None:
                continue
            self._use(glyph.shape)
            octave = self._clef_octave(glyph.box)
            staff = self._system.staves[index]
            position = staff.position_of(glyph.match.anchor_y)
            clefs.append(Clef(glyph.box.x0, index, step + 7 * octave, position))
        return sorted(clefs, key=lambda clef: clef.x)

    def _clef_octave(self, clef: Box) -> int:
        for glyph in self._glyphs:
            digit = DIGIT_NAME.match(glyph.name)
            is_centered = abs(glyph.box.center_x - clef.center_x) < self._space
            if digit is None or digit.group(1) != "8" or not is_centered:
                continue
            if self._is_part_of_number(glyph.box):
                continue
            if 0 <= glyph.box.y0 - clef.y1 + 0.5 * self._space < 1.5 * self._space:
                self._use(glyph.shape)
                return -1
            if 0 <= clef.y0 - glyph.box.y1 + 0.5 * self._space < 1.5 * self._space:
                self._use(glyph.shape)
                return 1
        return 0

    def _is_part_of_number(self, digit: Box) -> bool:
        return any(
            0.7 * digit.height < shape.box.height < 1.3 * digit.height
            and abs(shape.box.center_y - digit.center_y) < 0.2 * self._space
            and 0.2 * self._space < abs(shape.box.center_x - digit.center_x) < 1.3 * self._space
            for shape in self._shapes
        )

    def _find_time_signatures(self) -> list[TimeSignature]:
        signatures: list[TimeSignature] = []
        for staff in self._system.staves:
            upper: list[tuple[Box, str, Shape]] = []
            lower: list[tuple[Box, str, Shape]] = []
            for glyph in self._glyphs:
                if glyph.name in ("timeSigCommon", "timeSigCutCommon"):
                    if abs(glyph.box.center_y - (staff.top + 2 * staff.space)) < 0.4 * staff.space:
                        self._use(glyph.shape)
                        signatures.append(TimeSignature(glyph.box.x0, Fraction(4)))
                    continue
                digit = DIGIT_NAME.match(glyph.name)
                if digit is None or not 1.6 <= glyph.box.height / staff.space <= 2.4:
                    continue
                offset = (glyph.box.center_y - staff.top) / staff.space
                if abs(offset - 1) < 0.3:
                    upper.append((glyph.box, digit.group(1), glyph.shape))
                elif abs(offset - 3) < 0.3:
                    lower.append((glyph.box, digit.group(1), glyph.shape))
            signatures.extend(self._pair_time_digits(upper, lower))
        return sorted(signatures, key=lambda signature: signature.x)

    def _pair_time_digits(
        self,
        upper: list[tuple[Box, str, Shape]],
        lower: list[tuple[Box, str, Shape]],
    ) -> list[TimeSignature]:
        signatures: list[TimeSignature] = []
        numerators = self._join_digits(upper)
        for bottom_box, bottom_text, bottom_shapes in self._join_digits(lower):
            for top_box, top_text, top_shapes in numerators:
                if abs(top_box.center_x - bottom_box.center_x) > self._space:
                    continue
                if int(bottom_text) not in (1, 2, 4, 8, 16, 32) or int(top_text) == 0:
                    continue
                for shape in (*bottom_shapes, *top_shapes):
                    self._use(shape)
                quarters = Fraction(4 * int(top_text), int(bottom_text))
                signatures.append(TimeSignature(min(top_box.x0, bottom_box.x0), quarters))
        return signatures

    def _join_digits(
        self,
        digits: list[tuple[Box, str, Shape]],
    ) -> list[tuple[Box, str, list[Shape]]]:
        joined: list[tuple[Box, str, list[Shape]]] = []
        for box, text, shape in sorted(digits, key=lambda item: item[0].x0):
            if joined and box.x0 - joined[-1][0].x1 < 0.6 * self._space:
                last_box, last_text, shapes = joined[-1]
                merged = Box(last_box.x0, last_box.y0, box.x1, last_box.y1)
                joined[-1] = (merged, last_text + text, [*shapes, shape])
            else:
                joined.append((box, text, [shape]))
        return joined

    def _find_heads(self) -> list[NoteHead]:
        heads: list[NoteHead] = []
        for glyph in self._glyphs:
            duration = HEAD_DURATIONS.get(glyph.name)
            if duration is None or not self._is_inside_music(glyph.box):
                continue
            index = self._staff_for_head(glyph.box)
            if index is None:
                continue
            self._use(glyph.shape)
            staff = self._system.staves[index]
            heads.append(
                NoteHead(
                    glyph.box,
                    index,
                    staff.position_of(glyph.box.center_y),
                    duration,
                    glyph.match.scale < GRACE_SCALE,
                )
            )
        return heads

    def _is_inside_music(self, box: Box) -> bool:
        staves = self._system.staves
        return staves[0].x0 <= box.center_x <= staves[0].x1

    def _staff_for_head(self, box: Box) -> int | None:
        choices: list[tuple[float, int]] = []
        for index, staff in enumerate(self._system.staves):
            position = staff.position_of(box.center_y)
            needed = [*range(-2, position - 1, -2), *range(10, position + 1, 2)]
            has_ledgers = all(self._has_ledger(box, staff.y_of(line)) for line in needed)
            if has_ledgers:
                distance = max(staff.top - box.center_y, box.center_y - staff.bottom, 0)
                choices.append((distance, index))
        return min(choices)[1] if choices else None

    def _has_ledger(self, head: Box, y: float) -> bool:
        tolerance = 0.2 * self._space
        return any(
            abs(line.center_y - y) < tolerance
            and line.x0 < head.center_x < line.x1
            and line.width < 6 * self._space
            for line in self._lines.horizontal
        )

    def _find_barlines(self, heads: Sequence[NoteHead]) -> list[Barline]:
        tolerance = 0.35 * self._space
        staves = self._system.staves
        columns: list[float] = []
        candidates = [
            line
            for line in self._lines.vertical
            if line.height >= 3.3 * self._space
            and not any(self._touches(head.box, line) for head in heads)
        ]
        for line in sorted(candidates, key=lambda item: item.center_x):
            crosses_all = all(
                any(
                    abs(other.center_x - line.center_x) < 0.3 * self._space
                    and other.y0 <= staff.top + tolerance
                    and other.y1 >= staff.bottom - tolerance
                    for other in candidates
                )
                for staff in staves
            )
            fits = line.y0 >= staves[0].top - tolerance and line.y1 <= staves[-1].bottom + tolerance
            is_left_edge = line.center_x < staves[0].x0 + self._space
            if crosses_all and fits and not is_left_edge:
                columns.append(line.center_x)
        groups: list[list[float]] = []
        for x in columns:
            if groups and x - groups[-1][-1] < 1.2 * self._space:
                groups[-1].append(x)
            else:
                groups.append([x])
        repeats = self._repeat_dots()
        barlines = [
            Barline(
                group[-1],
                any(0 < group[0] - x < 1.5 * self._space for x in repeats),
                any(0 < x - group[-1] < 1.5 * self._space for x in repeats),
            )
            for group in groups
        ]
        right_edge = max(staff.x1 for staff in staves)
        if not barlines or barlines[-1].x < right_edge - 4 * self._space:
            has_music_after = any(
                head.box.x0 > (barlines[-1].x if barlines else staves[0].x0) for head in heads
            )
            if has_music_after:
                barlines.append(Barline(right_edge))
        return barlines

    def _repeat_dots(self) -> list[float]:
        dots = [glyph for glyph in self._glyphs if glyph.name == "augmentationDot"]
        columns: list[float] = []
        for staff in self._system.staves:
            upper_y = staff.top + 1.5 * staff.space
            lower_y = staff.top + 2.5 * staff.space
            for upper in dots:
                if abs(upper.box.center_y - upper_y) > 0.2 * staff.space:
                    continue
                for lower in dots:
                    is_pair = (
                        abs(lower.box.center_y - lower_y) < 0.2 * staff.space
                        and abs(lower.box.center_x - upper.box.center_x) < 0.1 * staff.space
                    )
                    near_bar = any(
                        abs(line.center_x - upper.box.center_x) < 1.6 * staff.space
                        and line.y0 <= staff.top + 0.35 * staff.space
                        and line.y1 >= staff.bottom - 0.35 * staff.space
                        for line in self._lines.vertical
                    )
                    if is_pair and near_bar:
                        self._use(upper.shape)
                        self._use(lower.shape)
                        columns.append(upper.box.center_x)
        return columns

    def _touches(self, head: Box, line: Box) -> bool:
        tolerance = 0.2 * self._space
        is_at_edge = (
            abs(line.center_x - head.x1) < tolerance or abs(line.center_x - head.x0) < tolerance
        )
        margin = 0.35 * self._space
        return is_at_edge and line.y0 - margin <= head.center_y <= line.y1 + margin

    def _find_stems(self, heads: Sequence[NoteHead], barlines: Sequence[Barline]) -> list[Stem]:
        stems: list[Stem] = []
        for line in self._lines.vertical:
            if line.height < 1.2 * self._space or line.width > 0.4 * self._space:
                continue
            attached = tuple(head for head in heads if self._touches(head.box, line))
            if not attached:
                continue
            above = min(head.box.center_y for head in attached) - line.y0
            below = line.y1 - max(head.box.center_y for head in attached)
            direction = StemDirection.UP if above > below else StemDirection.DOWN
            stems.append(Stem(line, attached, direction))
        return stems

    def _find_beams(self, stems: Sequence[Stem]) -> list[Shape]:
        beams: list[Shape] = []
        for shape in self._shapes:
            if id(shape) in self._used or len(shape.contours) != 1 or shape.is_curved:
                continue
            if shape.box.width < 0.6 * self._space or len(shape.contours[0]) > 9:
                continue
            thickness = polygon_area(shape.contours[0]) / shape.box.width / self._space
            if not 0.2 <= thickness <= 0.8:
                continue
            is_tremolo = shape.box.width < 2 * self._space and any(
                abs(stem.x - shape.box.center_x) < 0.25 * self._space
                and stem.line.y0 < shape.box.center_y < stem.line.y1
                for stem in stems
            )
            if not is_tremolo and any(self._beam_height(shape, stem) is not None for stem in stems):
                self._use(shape)
                beams.append(shape)
        return beams

    def _beam_height(self, beam: Shape, stem: Stem) -> float | None:
        margin = 0.25 * self._space
        if not beam.box.x0 - margin <= stem.x <= beam.box.x1 + margin:
            return None
        inset = min(0.05 * self._space, beam.box.width / 4)
        x = min(max(stem.x, beam.box.x0 + inset), beam.box.x1 - inset)
        flipped = [(point[1], point[0]) for point in beam.contours[0]]
        crossings = [crossing for crossing, _ in row_crossings(flipped, x)]
        if not crossings:
            return None
        height = (min(crossings) + max(crossings)) / 2
        reach = 0.6 * self._space
        if not stem.line.y0 - reach <= height <= stem.line.y1 + reach:
            return None
        return height

    def _stem_levels(
        self,
        stem: Stem,
        beams: Sequence[Shape],
    ) -> tuple[int, frozenset[int], float]:
        heights: list[float] = []
        members: set[int] = set()
        for index, beam in enumerate(beams):
            height = self._beam_height(beam, stem)
            if height is None:
                continue
            members.add(index)
            if all(abs(height - other) > 0.3 * self._space for other in heights):
                heights.append(height)
        flag_level = 0
        flag_edge = stem.x
        for glyph in self._glyphs:
            level = FLAG_LEVELS.get(re.sub(r"(Up|Down)$", "", glyph.name))
            if level is None or abs(glyph.box.x0 - stem.x) > 0.35 * self._space:
                continue
            if glyph.box.y0 - 0.5 * self._space <= stem.free_end <= glyph.box.y1 + 0.5 * self._space:
                self._use(glyph.shape)
                flag_level = max(flag_level, level)
                flag_edge = max(flag_edge, glyph.box.x1)
        return max(len(heights), flag_level), frozenset(members), flag_edge

    def _note_events(
        self,
        heads: Sequence[NoteHead],
        stems: Sequence[Stem],
        beams: Sequence[Shape],
        warnings: list[str],
    ) -> list[Event]:
        events: list[Event] = []
        stemmed: set[int] = set()
        for stem in stems:
            levels, members, flag_edge = self._stem_levels(stem, beams)
            for staff in sorted({head.staff for head in stem.heads}):
                attached = tuple(head for head in stem.heads if head.staff == staff)
                stemmed.update(id(head) for head in attached)
                base = min(head.base_duration for head in attached)
                duration = base / 2**levels if base <= 1 else base
                width = attached[0].box.width
                x = stem.x - width if stem.direction is StemDirection.UP else stem.x
                events.append(
                    Event(
                        x,
                        staff,
                        duration * self._dot_factor(attached, flag_edge),
                        attached,
                        stem.direction,
                        members,
                        all(head.is_grace for head in attached),
                    )
                )
        loose = sorted(
            (head for head in heads if id(head) not in stemmed),
            key=lambda head: (head.staff, head.box.x0),
        )
        clusters: list[list[NoteHead]] = []
        for head in loose:
            last = clusters[-1][0] if clusters else None
            if (
                last is not None
                and last.staff == head.staff
                and head.box.x0 - last.box.x0 < 1.6 * self._space
                and head.base_duration == last.base_duration
            ):
                clusters[-1].append(head)
            else:
                clusters.append([head])
        for cluster in clusters:
            if cluster[0].base_duration <= 2:
                warnings.append("a note without a stem was read as is")
            attached = tuple(cluster)
            events.append(
                Event(
                    cluster[0].box.x0,
                    cluster[0].staff,
                    cluster[0].base_duration * self._dot_factor(attached),
                    attached,
                    is_grace=all(head.is_grace for head in attached),
                )
            )
        return events

    def _find_tremolos(self, events: Sequence[Event], stems: Sequence[Stem]) -> list[Tremolo]:
        bars = [
            shape.box
            for shape in self._shapes
            if id(shape) not in self._used
            and len(shape.contours) == 1
            and not shape.is_curved
            and len(shape.contours[0]) <= 9
            and shape.box.width >= 0.6 * self._space
            and 0.2
            <= polygon_area(shape.contours[0]) / shape.box.width / self._space
            <= 0.8
        ]
        tremolos: list[Tremolo] = []
        taken: set[int] = set()
        stemmed = [event for event in events if event.heads and not event.is_grace]
        for first in stemmed:
            if first.stem is StemDirection.NONE or first.beams or id(first) in taken:
                continue
            second = next(
                (
                    event
                    for event in stemmed
                    if event.staff == first.staff
                    and event.stem is first.stem
                    and event.x > first.x
                ),
                None,
            )
            if second is None or second.beams or second.duration != first.duration:
                continue
            left, right = self._stem_x(first), self._stem_x(second)
            spans = [stem.line for stem in stems if set(stem.heads) & {*first.heads, *second.heads}]
            top = min((line.y0 for line in spans), default=0.0)
            bottom = max((line.y1 for line in spans), default=0.0)
            strokes = [
                box
                for box in bars
                if left < box.x0
                and box.x1 < right
                and box.width > 0.3 * (right - left)
                and top <= box.center_y <= bottom
            ]
            if not strokes:
                continue
            taken.add(id(second))
            tremolos.append(
                Tremolo(
                    replace(first, duration=first.duration / 2),
                    replace(second, duration=second.duration / 2),
                    Fraction(1, 2 ** len(strokes)),
                )
            )
        return tremolos

    def _dot_factor(self, heads: Sequence[NoteHead], flag_edge: float = 0.0) -> Fraction:
        right = max(flag_edge, *(head.box.x1 for head in heads))
        count = 0
        for head in heads:
            count = max(count, self._count_dots(head.box, right))
        return Fraction(2 ** (count + 1) - 1, 2**count)

    def _column_edge(self, anchor: Box, right: float) -> float:
        members = [
            glyph.box.x1
            for glyph in self._glyphs
            if (glyph.name in HEAD_DURATIONS or glyph.name.startswith("flag"))
            and anchor.x0 - 1.5 * self._space < glyph.box.x0 <= right + 0.1 * self._space
            and abs(glyph.box.center_y - anchor.center_y) < 8 * self._space
        ]
        return max([right, *members])

    def _belongs_to_later_head(self, dot: Box, anchor: Box) -> bool:
        return any(
            glyph.name in HEAD_DURATIONS
            and glyph.box.x0 > anchor.x0 + 0.5 * self._space
            and glyph.box.x1 < dot.x0
            and abs(glyph.box.center_y - dot.center_y)
            <= abs(anchor.center_y - dot.center_y) + 0.1 * self._space
            for glyph in self._glyphs
        )

    def _count_dots(self, anchor: Box, right: float) -> int:
        right = self._column_edge(anchor, right)
        dots = [
            glyph.box
            for glyph in self._glyphs
            if glyph.name == "augmentationDot"
            and id(glyph.shape) not in self._used
            and glyph.box.x0 > anchor.x1
            and glyph.box.x0 < right + 3 * self._space
            and abs(glyph.box.center_y - anchor.center_y) < 0.7 * self._space
            and not self._is_articulation(glyph.box)
            and not self._belongs_to_later_head(glyph.box, anchor)
        ]
        dots.sort(key=lambda box: box.x0)
        count = 0
        edge = right + 0.9 * self._space
        previous_x = float("-inf")
        for dot in dots:
            if dot.x0 - previous_x < 0.2 * self._space:
                continue
            if dot.x0 > edge:
                break
            previous_x = dot.x0
            count += 1
            edge = dot.x1 + 0.6 * self._space
        return min(count, 3)

    def _is_articulation(self, dot: Box) -> bool:
        return any(
            glyph.name in HEAD_DURATIONS
            and abs(glyph.box.center_x - dot.center_x) < 0.35 * self._space
            and abs(glyph.box.center_y - dot.center_y) < 2 * self._space
            and not self._is_on_stem_side(dot, glyph.box)
            for glyph in self._glyphs
        )

    def _is_on_stem_side(self, dot: Box, head: Box) -> bool:
        return any(
            (stem.direction is StemDirection.UP) == (dot.center_y < head.center_y)
            for stem in self._stems
            if any(
                abs(member.box.x0 - head.x0) + abs(member.box.y0 - head.y0) < 0.1 * self._space
                for member in stem.heads
            )
        )

    def _rest_events(self, stems: Sequence[Stem], beams: Sequence[Shape]) -> list[Event]:
        events: list[Event] = []
        for glyph in self._glyphs:
            duration = REST_DURATIONS.get(glyph.name)
            index = self._nearest_staff(glyph.box.center_y)
            margin = 1.5 if glyph.match.confidence < DISPLACED_REST_CONFIDENCE else 5.0
            is_near_staff = self._staff_containing(glyph.box.center_y, margin) is not None
            if duration is None or not is_near_staff or not self._is_own(glyph.box):
                continue
            if not self._is_inside_music(glyph.box):
                continue
            self._use(glyph.shape)
            dots = self._count_dots(self._rest_dot_anchor(glyph.box), glyph.box.x1)
            factor = Fraction(2 ** (dots + 1) - 1, 2**dots)
            events.append(Event(glyph.box.x0, index, duration * factor))
        for shape in self._shapes:
            rest = self._block_rest(shape, stems)
            if rest is not None:
                events.append(rest)
        return events

    def _rest_dot_anchor(self, box: Box) -> Box:
        y = box.y0 + min(box.height / 2, 0.6 * self._space)
        return Box(box.x0, y, box.x1, y)

    def _block_rest(self, shape: Shape, stems: Sequence[Stem]) -> Event | None:
        box = shape.box
        if id(shape) in self._used or not 0.8 <= box.width / self._space <= 2:
            return None
        if not 0.32 <= box.height / self._space <= 0.68:
            return None
        if polygon_area(shape.contours[0]) < 0.8 * box.width * box.height:
            return None
        index = self._staff_containing(box.center_y)
        if index is None and self._rests_on_ledger(box):
            index = self._nearest_staff(box.center_y)
        if index is None or not self._is_inside_music(box):
            return None
        staff = self._system.staves[index]
        lines_down = (box.center_y - staff.top) / staff.space
        hangs = lines_down - round(lines_down) > 0
        self._use(shape)
        dots = self._count_dots(box, box.x1)
        factor = Fraction(2 ** (dots + 1) - 1, 2**dots)
        if hangs:
            return Event(box.x0, index, Fraction(4) * factor, fills_measure=dots == 0)
        return Event(box.x0, index, Fraction(2) * factor)

    def _rests_on_ledger(self, box: Box) -> bool:
        return self._is_own(box) and any(
            line.x0 < box.x0
            and line.x1 > box.x1
            and min(abs(line.center_y - box.y0), abs(line.center_y - box.y1)) < 0.15 * self._space
            for line in self._lines.horizontal
        )

    def _find_accidentals(self, heads: Sequence[NoteHead]) -> list[Accidental]:
        accidentals: list[Accidental] = []
        for glyph in self._glyphs:
            alteration = ALTERATIONS.get(glyph.name)
            if alteration is None or not self._is_inside_music(glyph.box):
                continue
            y = glyph.box.center_y
            if alteration < 0:
                y = glyph.box.y1 - 0.29 * glyph.box.height
            owners = [
                head
                for head in heads
                if abs(head.box.center_y - y) < 0.3 * self._space
                and -0.1 * self._space < head.box.x0 - glyph.box.x1 < 5 * self._space
            ]
            index = (
                min(owners, key=lambda head: head.box.x0).staff
                if owners
                else self._nearest_staff(y)
            )
            position = self._system.staves[index].position_of(y)
            if not owners and not -2 <= position <= 10:
                continue
            self._use(glyph.shape)
            accidentals.append(Accidental(glyph.box, index, position, alteration))
        return sorted(accidentals, key=lambda accidental: accidental.box.x0)

    def _attach_ties(self, heads: Sequence[NoteHead], notation: SystemNotation) -> None:
        if not notation.events:
            return
        first_x = min(event.x for event in notation.events)
        last_bar = notation.barlines[-1].x if notation.barlines else notation.x1
        arcs = [shape for shape in self._shapes if self._is_arc(shape)]
        links: list[tuple[float, float, int, NoteHead, NoteHead]] = []
        for index, arc in enumerate(arcs):
            left, right = min(arc.contours[0]), max(arc.contours[0])
            starts = [head for head in heads if self._arc_leaves(head, left)]
            ends = [head for head in heads if self._arc_arrives(head, right)]
            links.extend(
                (
                    round(b.box.x0 - a.box.x0, 1),
                    abs(a.box.center_y - left[1]) + abs(b.box.center_y - right[1]),
                    index,
                    a,
                    b,
                )
                for a in starts
                for b in ends
                if a.staff == b.staff and a.position == b.position and a.box.x1 < b.box.x0
            )
            if any(link[2] == index for link in links):
                continue
            if starts and right[0] > last_bar - 2 * self._space:
                nearest = min(starts, key=lambda head: abs(head.box.center_y - left[1]))
                nearest.starts_tie = True
            elif ends and left[0] < first_x:
                nearest = min(ends, key=lambda head: abs(head.box.center_y - right[1]))
                nearest.ends_tie = True
        taken: set[tuple[int, int]] = set()
        joined: set[int] = set()
        for _, _, index, start, end in sorted(links, key=lambda link: link[:3]):
            if index in joined or (id(start), id(end)) in taken:
                continue
            joined.add(index)
            taken.add((id(start), id(end)))
            start.starts_tie = True
            end.ends_tie = True
            self._use(arcs[index])

    def _is_arc(self, shape: Shape) -> bool:
        if not shape.is_curved or id(shape) in self._used or shape.character:
            return False
        if shape.box.width < 0.8 * self._space:
            return False
        average = polygon_area(shape.contours[0]) / shape.box.width / self._space
        return len(shape.contours) == 1 and 0.02 < average < 0.35 and shape.box.height < shape.box.width

    def _arc_leaves(self, head: NoteHead, left: tuple[float, float]) -> bool:
        return (
            head.box.center_x - 0.3 * self._space <= left[0] <= head.box.x1 + 1.5 * self._space
            and abs(head.box.center_y - left[1]) < 1.4 * self._space
        )

    def _arc_arrives(self, head: NoteHead, right: tuple[float, float]) -> bool:
        return (
            head.box.x0 - 1.5 * self._space <= right[0] <= head.box.center_x + 0.3 * self._space
            and abs(head.box.center_y - right[1]) < 1.4 * self._space
        )

    def _loose_digits(self) -> list[tuple[Box, int]]:
        digits: list[tuple[Box, int]] = []
        for shape in self._shapes:
            height = shape.box.height / self._space
            if id(shape) in self._used or not 0.7 <= height <= 2.6:
                continue
            if shape.character is not None and shape.character.isascii() and shape.character.isalpha():
                continue
            if shape.character is not None and shape.character.isdigit():
                digits.append((shape.box, int(shape.character)))
                continue
            match = classify_music_glyph(shape, self._space)
            name = DIGIT_NAME.match(match.name) if match is not None else None
            if name is not None:
                digits.append((shape.box, int(name.group(1))))
                continue
            character = classify_character(shape) or classify_thin_character(shape)
            if character is not None and character.isdigit():
                digits.append((shape.box, int(character)))
        return digits

    def _find_tuplets(
        self,
        digits: Sequence[tuple[Box, int]],
        beams: Sequence[Shape],
        stems: Sequence[Stem],
        events: Sequence[Event],
    ) -> list[Tuplet]:
        tuplets: list[Tuplet] = []
        for box, count in digits:
            if count not in (2, 3, 4, 5, 6, 7, 9):
                continue
            bracket = self._tuplet_bracket(box)
            if bracket is not None:
                staff = self._staff_of_span(bracket, box, stems)
                tuplets.append(Tuplet(staff, bracket[0], bracket[1], count))
                continue
            run = self._beamed_run_at_digit(box, count, beams, events)
            if run is not None:
                tuplets.append(
                    Tuplet(run[0].staff, run[0].x, run[-1].x, count, members=frozenset(run))
                )
                continue
            beam_index = self._beam_under_digit(box, beams)
            if beam_index is None:
                continue
            beam = beams[beam_index]
            members = [stem for stem in stems if self._beam_height(beam, stem) is not None]
            if len(members) > 1:
                staff = members[0].heads[0].staff
                tuplets.append(Tuplet(staff, beam.box.x0, beam.box.x1, count, beam_index))
        return tuplets

    def _beamed_run_at_digit(
        self,
        digit: Box,
        count: int,
        beams: Sequence[Shape],
        events: Sequence[Event],
    ) -> list[Event] | None:
        near = {
            index
            for index, beam in enumerate(beams)
            if beam.box.x0 - self._space < digit.center_x < beam.box.x1 + self._space
            and max(beam.box.y0 - digit.y1, digit.y0 - beam.box.y1) < 2 * self._space
        }
        members = [event for event in events if near & event.beams]
        if not members:
            return None
        staff = min(members, key=lambda event: abs(event.x - digit.center_x)).staff
        beamed = [event for event in members if event.staff == staff]
        with_rests = [
            event
            for event in events
            if event.staff == staff
            and beamed[0].x <= event.x <= beamed[-1].x
            and (near & event.beams or not event.heads)
        ]
        return self._tuplet_run(digit, count, beamed) or self._tuplet_run(digit, count, with_rests)

    def _tuplet_run(
        self,
        digit: Box,
        count: int,
        members: Sequence[Event],
    ) -> list[Event] | None:
        choices: list[tuple[float, list[Event]]] = []
        for first in range(len(members)):
            for last in range(first + 1, len(members)):
                run = list(members[first : last + 1])
                unit = sum((event.duration for event in run), Fraction(0)) / count
                middle = (self._stem_x(run[0]) + self._stem_x(run[-1])) / 2
                distance = abs(middle - digit.center_x)
                is_whole = unit.numerator == 1 and unit.denominator in BEAMED_UNITS
                if is_whole and distance < 1.3 * self._space:
                    choices.append((distance, run))
        if not choices:
            return None
        closest = min(distance for distance, _ in choices)
        best = [run for distance, run in choices if distance < closest + 0.3 * self._space]
        return min(best, key=len)

    def _stem_x(self, event: Event) -> float:
        if event.stem is StemDirection.UP and event.heads:
            return event.x + event.heads[0].box.width
        return event.x

    def _beam_under_digit(self, digit: Box, beams: Sequence[Shape]) -> int | None:
        choices: list[tuple[float, int]] = []
        for index, beam in enumerate(beams):
            distance = max(beam.box.y0 - digit.y1, digit.y0 - beam.box.y1)
            is_centered = abs(beam.box.center_x - digit.center_x) < 1.2 * self._space
            if is_centered and distance < 2 * self._space:
                choices.append((distance, index))
        return min(choices)[1] if choices else None

    def _tuplet_bracket(self, digit: Box) -> tuple[float, float] | None:
        near = [
            line
            for line in self._sloped_lines()
            if min(abs(line.y0 - digit.center_y), abs(line.y1 - digit.center_y)) < 0.8 * self._space
        ]
        left = [line for line in near if 0 <= digit.x0 - line.x1 < 1.2 * self._space]
        right = [line for line in near if 0 <= line.x0 - digit.x1 < 1.2 * self._space]
        if not left or not right:
            return None
        return min(line.x0 for line in left), max(line.x1 for line in right)

    def _sloped_lines(self) -> list[Box]:
        lines = [
            line
            for line in self._lines.horizontal
            if line.width < 0.5 * (self._system.staves[0].x1 - self._system.staves[0].x0)
        ]
        lines.extend(
            segment.box
            for segment in self._segments
            if 0.1 * self._space < segment.box.height < 0.5 * segment.box.width
            and segment.box.width >= 0.8 * self._space
        )
        for shape in self._shapes:
            box = shape.box
            if shape.is_curved or id(shape) in self._used or box.width < 0.8 * self._space:
                continue
            if polygon_area(shape.contours[0]) / box.width < 0.2 * self._space:
                lines.append(box)
        return lines

    def _staff_of_span(
        self,
        span: tuple[float, float],
        digit: Box,
        stems: Sequence[Stem],
    ) -> int:
        inside = [stem for stem in stems if span[0] - self._space <= stem.x <= span[1] + self._space]
        if not inside:
            return self._nearest_staff(digit.center_y)
        nearest = min(
            inside,
            key=lambda stem: min(
                abs(stem.line.y0 - digit.center_y),
                abs(stem.line.y1 - digit.center_y),
            ),
        )
        return nearest.heads[0].staff

    def _find_octave_shifts(self, digits: Sequence[tuple[Box, int]]) -> list[OctaveShift]:
        shifts: list[OctaveShift] = []
        for box, digit in digits:
            start = box.x0 if digit == 8 else self._fifteen_start(box, digits)
            line_end = self._dashed_line_end(box)
            if digit not in (5, 8) or start is None or line_end is None:
                continue
            end, line_y = line_end
            is_above = self._line_faces_down(box, end, line_y)
            index = self._shifted_staff(box, is_above)
            if index is None:
                continue
            if is_above is None:
                is_above = box.center_y < self._system.staves[index].top
            octaves = 1 if digit == 8 else 2
            shifts.append(OctaveShift(index, start, end, 12 * octaves * (1 if is_above else -1)))
        return shifts

    def _fifteen_start(self, five: Box, digits: Sequence[tuple[Box, int]]) -> float | None:
        return next(
            (
                box.x0
                for box, digit in digits
                if digit == 1
                and abs(box.center_y - five.center_y) < 0.3 * self._space
                and 0 < five.center_x - box.center_x < 1.5 * self._space
            ),
            None,
        )

    def _shifted_staff(self, digit: Box, is_above: bool | None) -> int | None:
        staves = self._system.staves
        if any(staff.top <= digit.center_y <= staff.bottom for staff in staves):
            return None
        if is_above is None:
            return self._nearest_staff(digit.center_y) if self._is_own(digit) else None
        if is_above:
            return next(
                (index for index, staff in enumerate(staves) if staff.top > digit.center_y),
                None,
            )
        above = [index for index, staff in enumerate(staves) if staff.bottom < digit.center_y]
        return above[-1] if above else None

    def _line_faces_down(self, digit: Box, end: float, line_y: float) -> bool | None:
        for line in self._lines.vertical:
            if abs(line.center_x - end) > 0.4 * self._space or line.height > 3 * self._space:
                continue
            if min(abs(line.y0 - line_y), abs(line.y1 - line_y)) < 0.4 * self._space:
                return line.center_y > line_y
        offset = (line_y - digit.center_y) / digit.height
        return offset < 0 if abs(offset) > 0.25 else None

    def _dashed_line_end(self, digit: Box) -> tuple[float, float] | None:
        dashes = sorted(
            (
                line
                for line in self._lines.horizontal
                if line.x0 > digit.center_x
                and digit.y0 - 0.5 * self._space <= line.center_y <= digit.y1 + 0.5 * self._space
            ),
            key=lambda line: line.x0,
        )
        end: float | None = None
        for dash in dashes:
            if dash.x0 - (end if end is not None else digit.x1 + 2.5 * self._space) > 2 * self._space:
                break
            end = max(end or 0.0, dash.x1)
        return (end, dashes[0].center_y) if end is not None else None

    def _find_voltas(
        self,
        digits: Sequence[tuple[Box, int]],
        barlines: Sequence[Barline],
    ) -> list[Volta]:
        voltas: list[Volta] = []
        top = self._system.top
        for line in self._lines.horizontal:
            if not self._is_own(line) or line.width < 4 * self._space or not top - 12 * self._space < line.center_y < top:
                continue
            has_hook = any(
                abs(hook.center_x - line.x0) < 0.4 * self._space
                and abs(hook.y0 - line.center_y) < 0.4 * self._space
                for hook in self._lines.vertical
            )
            numbers = frozenset(
                digit
                for box, digit in digits
                if 0 < box.x0 - line.x0 < 5 * self._space
                and 0 < box.center_y - line.center_y < 3 * self._space
            )
            starts_at_bar = any(abs(bar.x - line.x0) < 3 * self._space for bar in barlines)
            if has_hook and numbers and starts_at_bar:
                voltas.append(Volta(line.x0, line.x1, numbers))
        return voltas

    def _read_text(self, notation: SystemNotation, metronomes_present: bool) -> None:
        loose = [shape for shape in self._shapes if id(shape) not in self._used and self._is_own(shape.box)]
        for line in read_text_lines(loose, self._space):
            mark = interpret_text(line)
            if mark is None or (mark.quarter_bpm is not None and metronomes_present):
                continue
            if mark.quarter_bpm is not None:
                notation.warnings.append(
                    f"tempo word {line.text!r} was estimated as {mark.quarter_bpm:g} BPM"
                )
            notation.marks.append(mark)
