#stellovate

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction
from importlib import import_module
from typing import Any

from roblox_piano.recognition.engine.placed_notes import TokenGroup
from roblox_piano.recognition.engine.sign_reader import SignReader
from roblox_piano.recognition.engine.staff_corrections import (
    correct_lengths,
    missed_ties,
    without_false_graces,
)
from roblox_piano.recognition.engine.staff_picture import StaffLines, StaffPicture

DARK_BELOW = 150
MARKED_BELOW = 200
LINES_PER_STAFF = 5
TIE_ENDS = "tie_ends"


def add_checks() -> None:
    _check_signs()
    _check_staves()
    _write_found_ties()


def _check_signs() -> None:
    network_module: Any = import_module("homr.transformer.staff2score")
    network_class = network_module.Staff2Score
    predict = network_class.predict
    readers: dict[int, SignReader] = {}

    def predict_and_look_again(network: Any, image: Any) -> Any:
        reader = readers.get(id(network))
        if reader is None:
            reader = readers[id(network)] = SignReader(network, network_module._transform)
        reader.start_staff()
        tokens = predict(network, image)
        reader.add_missed_signs(image, tokens)
        return tokens

    network_class.predict = predict_and_look_again


def _check_staves() -> None:
    staff_module: Any = import_module("homr.staff_parsing")
    parse_staff = staff_module.parse_staff_tromr

    def parse_and_check(staff: Any, staff_image: Any, config: Any) -> Any:
        tokens = parse_staff(staff=staff, staff_image=staff_image, config=config)
        picture = _staff_picture(staff, staff_image)
        if picture is None:
            return tokens
        tokens = without_false_graces(tokens, _token_groups(tokens), picture)
        correct_lengths(_token_groups(tokens), picture)
        for first, second in missed_ties(_token_groups(tokens), picture):
            setattr(first, TIE_ENDS, (*getattr(first, TIE_ENDS, ()), "start"))
            setattr(second, TIE_ENDS, (*getattr(second, TIE_ENDS, ()), "stop"))
        return tokens

    staff_module.parse_staff_tromr = parse_and_check


def _write_found_ties() -> None:
    builder_class: Any = import_module("homr.music_xml.builder").PartBuilder
    passes: list[Any] = import_module("homr.music_xml_generator").PASSES
    write_note = builder_class.note

    def write_note_with_ties(
        builder: Any, symbol: Any, layer: int, is_chord: bool, start: int
    ) -> Any:
        note = write_note(builder, symbol, layer, is_chord, start)
        setattr(note, TIE_ENDS, getattr(symbol, TIE_ENDS, ()))
        return note

    def add_found_ties(part: Any) -> None:
        for measure in part.measures:
            for note in measure.notes():
                note.ties.extend(
                    end for end in getattr(note, TIE_ENDS, ()) if end not in note.ties
                )

    builder_class.note = write_note_with_ties
    passes.append(add_found_ties)


def _staff_picture(staff: Any, image: Any) -> StaffPicture | None:
    staff_count = 2 if staff.is_grandstaff else 1
    places = [
        (float(point.x), [float(y) for y in point.y])
        for point in staff.grid
        if len(point.y) == staff_count * LINES_PER_STAFF
    ]
    if not places:
        return None
    lines = [
        [
            StaffLines(x, tuple(heights[number * LINES_PER_STAFF :][:LINES_PER_STAFF]))
            for x, heights in places
        ]
        for number in range(staff_count)
    ]
    grey = image if image.ndim == 2 else image[..., 0]
    return StaffPicture(grey.tolist(), lines, DARK_BELOW, MARKED_BELOW)


def _token_groups(tokens: Sequence[Any]) -> list[TokenGroup]:
    group_module: Any = import_module("homr.music_xml.tokens")
    groups = []
    measure = 0
    for token in tokens:
        token._duration = None
    for chord in group_module.group_into_chords(list(tokens)):
        groups.append(
            TokenGroup(
                tuple(chord.symbols),
                Fraction(chord.start),
                tuple(_length(token) for token in chord.symbols),
                measure,
                chord.is_barline(),
            )
        )
        measure += chord.is_barline()
    return groups


def _length(token: Any) -> Fraction:
    if not token.rhythm.startswith(("note", "rest")):
        return Fraction(0)
    return Fraction(token.get_duration().fraction)
