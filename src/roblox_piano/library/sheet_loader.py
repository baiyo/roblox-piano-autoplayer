#stellovate

from __future__ import annotations

from pathlib import Path
from threading import Lock

from roblox_piano.recognition.errors import UnsupportedSheetError
from roblox_piano.recognition.scanned_pdf import ScannedPdfError, read_scanned_pdf
from roblox_piano.recognition.vector_pdf import read_vector_pdf
from roblox_piano.score.model import Score
from roblox_piano.score.musicxml import MusicXmlError, read_musicxml
from roblox_piano.score.storage import ScoreFormatError, load_score

MUSICXML_SUFFIXES = frozenset({".musicxml", ".mxl", ".xml"})
SHEET_SUFFIXES = MUSICXML_SUFFIXES | {".pdf", ".json"}
PYMUPDF_LOCK = Lock()


class SheetError(Exception):
    pass


def _read_pdf(path: Path) -> Score:
    try:
        with PYMUPDF_LOCK:
            return read_vector_pdf(path)
    except UnsupportedSheetError:
        return read_scanned_pdf(path)


def load_sheet(path: Path) -> Score:
    if not path.is_file():
        raise SheetError(f"File not found: {path}")
    suffix = path.suffix.lower()
    try:
        if suffix == ".pdf":
            return _read_pdf(path)
        if suffix == ".json":
            return load_score(path)
        if suffix in MUSICXML_SUFFIXES:
            return read_musicxml(path)
    except (ScannedPdfError, MusicXmlError, ScoreFormatError, OSError) as error:
        raise SheetError(str(error)) from error
    raise SheetError("Give me a sheet music .pdf, a MusicXML file or a converted .json song.")
