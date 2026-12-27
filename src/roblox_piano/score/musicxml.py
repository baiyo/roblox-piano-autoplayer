#stellovate

from __future__ import annotations

import zipfile
from fractions import Fraction
from pathlib import Path
from xml.etree.ElementTree import Element, ParseError, TreeBuilder
from xml.parsers import expat

from roblox_piano.recognition.notation import MarkKind
from roblox_piano.recognition.performance import perform
from roblox_piano.score.model import Score
from roblox_piano.score.musicxml_part import LabelledMeasure, PartReader
from roblox_piano.score.musicxml_values import MusicXmlError

MAX_XML_BYTES = 64 * 1024 * 1024
MAX_ARCHIVE_ENTRIES = 1000


def read_musicxml(path: Path, *, is_scan: bool = False) -> Score:
    """Read a .musicxml, .xml or .mxl file, or what the picture engine wrote for a scan."""
    root = _parse_xml(_read_document(path))
    if root.tag != "score-partwise":
        raise MusicXmlError(f"{path.name} is not a part-by-part MusicXML score.")
    measures, warnings = _read_measures(root, is_scan)
    if not any(measure.heads for measure in measures):
        raise MusicXmlError(f"No notes were found in {path.name}.")
    title = _read_title(root) or path.stem
    return perform(title, measures, [*_find_length_warnings(measures), *warnings])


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


def _read_measures(root: Element, is_scan: bool) -> tuple[list[LabelledMeasure], list[str]]:
    measures: list[LabelledMeasure] = []
    warnings: list[str] = []
    first_staff = 0
    for part_index, part in enumerate(root.findall("part")):
        reader = PartReader(part_index, first_staff, measures, is_scan)
        for index, element in enumerate(part.findall("measure")):
            if index == len(measures):
                label = element.get("number") or str(index + 1)
                measures.append(LabelledMeasure(Fraction(0), label=label))
            reader.read_measure(element, index)
        first_staff += reader.staff_count
        warnings.extend(warning for warning in reader.warnings if warning not in warnings)
    warnings.extend(_settle_tempo_words(measures))
    return measures, warnings


def _settle_tempo_words(measures: list[LabelledMeasure]) -> list[str]:
    """A tempo word such as Allegro only counts where the bar has no exact tempo."""
    warnings: list[str] = []
    for measure in measures:
        tempos = [mark for _, mark in measure.marks if mark.kind is MarkKind.TEMPO]
        if any(not mark.is_estimated for mark in tempos):
            measure.marks = [item for item in measure.marks if not item[1].is_estimated]
        elif tempos:
            warnings.append(
                f"The tempo word in measure {measure.label} "
                f"was estimated as {tempos[0].quarter_bpm:g} BPM."
            )
    return warnings


def _find_length_warnings(measures: list[LabelledMeasure]) -> list[str]:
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
