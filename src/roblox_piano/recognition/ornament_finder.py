#stellovate

from __future__ import annotations

from roblox_piano.recognition.expression_area import ExpressionArea, NamedShape
from roblox_piano.recognition.geometry import Box
from roblox_piano.recognition.glyph_classifier import classify_music_glyph
from roblox_piano.recognition.head_finder import ALTERATIONS
from roblox_piano.recognition.notation import Event, NoteHead, Ornament

ORNAMENTS = {
    "ornamentTrill": Ornament.TRILL,
    "ornamentTremblement": Ornament.TRILL,
    "ornamentShortTrill": Ornament.UPPER_MORDENT,
    "ornamentMordent": Ornament.LOWER_MORDENT,
    "ornamentTurn": Ornament.TURN,
    "ornamentTurnUp": Ornament.TURN,
    "ornamentTurnInverted": Ornament.INVERTED_TURN,
    "ornamentTurnSlash": Ornament.INVERTED_TURN,
}
DELAYED = {
    Ornament.TURN: Ornament.DELAYED_TURN,
    Ornament.INVERTED_TURN: Ornament.DELAYED_INVERTED_TURN,
}
SMALLEST_SCALE = 0.7
SIGN_REACH = 7.0
PRINTED_SIGN_REACH = 2.2
TRILL_NOTE_REACH = 4.0


class OrnamentFinder:
    def __init__(self, area: ExpressionArea) -> None:
        self._area = area
        self._space = area.space

    def find(self) -> None:
        for sign in self._area.named_shapes():
            ornament = ORNAMENTS.get(sign.name)
            if ornament is None or sign.scale < SMALLEST_SCALE or self._is_in_wavy_line(sign):
                continue
            owner = self._area.event_at(sign.shape.box, SIGN_REACH)
            if owner is None and ornament in DELAYED:
                owner = self._note_before(sign.shape.box)
                ornament = DELAYED[ornament]
            if owner is None:
                continue
            self._area.use([sign.shape])
            head = max(owner.heads, key=lambda item: item.position)
            head.ornament = ornament
            self._read_printed_signs(sign.shape.box, head)
            if ornament is Ornament.TRILL:
                self._read_small_trill_note(owner, head)

    def _is_in_wavy_line(self, sign: NamedShape) -> bool:
        """The line after a trill is made of pieces that look like a mordent."""
        box = sign.shape.box
        return any(
            other is not sign.shape
            and abs(other.box.center_y - box.center_y) < 0.2 * self._space
            and abs(other.box.height - box.height) < 0.1 * self._space
            and abs(other.box.width - box.width) < 0.1 * self._space
            and abs(other.box.center_x - box.center_x) < 1.2 * box.width
            for other in self._area.shapes
        )

    def _note_before(self, box: Box) -> Event | None:
        """A turn between two notes is played at the end of the first one."""
        before = [
            event
            for event in self._area.note_events
            if event.x < box.center_x
            and not event.is_grace
            and self._area.staff_distance(event.staff, box.center_y) < 4 * self._space
        ]
        return max(before, key=lambda event: event.x, default=None)

    def _read_printed_signs(self, ornament: Box, head: NoteHead) -> None:
        for shape in self._area.shapes:
            box = shape.box
            match = classify_music_glyph(shape, self._space)
            if match is None or match.name not in ALTERATIONS or self._area.is_used(shape):
                continue
            is_centered = abs(box.center_x - ornament.center_x) < 0.8 * self._space
            above = ornament.y0 - box.y1
            below = box.y0 - ornament.y1
            reach = PRINTED_SIGN_REACH * self._space
            is_beside = (
                -0.3 * self._space < box.x0 - ornament.x1 < 0.8 * self._space
                and box.y0 < ornament.y1
                and box.y1 > ornament.y0
            )
            if is_beside or (is_centered and -0.3 * self._space < above < reach):
                if head.ornament is Ornament.LOWER_MORDENT:
                    head.sign_below = ALTERATIONS[match.name]
                else:
                    head.sign_above = ALTERATIONS[match.name]
                self._area.use([shape])
            elif is_centered and -0.3 * self._space < below < reach:
                if head.ornament is Ornament.TRILL or head.ornament is Ornament.UPPER_MORDENT:
                    head.sign_above = ALTERATIONS[match.name]
                else:
                    head.sign_below = ALTERATIONS[match.name]
                self._area.use([shape])

    def _read_small_trill_note(self, owner: Event, head: NoteHead) -> None:
        """A small note without a stem after a trill names the note to trill with."""
        for event in self._area.note_events:
            distance = event.x - owner.x
            is_trill_note = (
                event.is_grace
                and not event.beams
                and event.is_stemless
                and event.staff == owner.staff
                and 0 < distance < TRILL_NOTE_REACH * self._space
            )
            if not is_trill_note:
                continue
            small = event.heads[0]
            small.is_silent = True
            head.sign_above = next(
                (
                    accidental.alteration
                    for accidental in self._area.notation.accidentals
                    if accidental.position == small.position
                    and accidental.staff == small.staff
                    and 0 <= small.box.x0 - accidental.box.x1 + 0.1 * self._space < self._space
                ),
                head.sign_above,
            )
