#stellovate

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from threading import Lock

from roblox_piano.library.score_cache import ScoreCache
from roblox_piano.recognition.errors import (
    ScannedPdfError,
    UnreadablePdfError,
    UnsupportedSheetError,
)
from roblox_piano.recognition.scanned_pdf import PICTURE_READER_VERSION, PictureReader
from roblox_piano.recognition.vector_pdf import read_vector_pdf
from roblox_piano.score.model import Score
from roblox_piano.score.musicxml import read_musicxml
from roblox_piano.score.musicxml_values import MusicXmlError
from roblox_piano.score.storage import ScoreFormatError, load_score

MUSICXML_SUFFIXES = frozenset({".musicxml", ".mxl", ".xml"})
SHEET_SUFFIXES = MUSICXML_SUFFIXES | {".pdf", ".json"}
PYMUPDF_LOCK = Lock()
CLOSE_WAIT_SECONDS = 5


class SheetError(Exception):
    pass


class SheetLoader:
    def __init__(self, cache_folder: Path) -> None:
        self._cache = ScoreCache(cache_folder, PICTURE_READER_VERSION)
        self._picture_reader = PictureReader()
        self._picture_lock = Lock()

    def load(self, path: Path, show_progress: Callable[[str], None]) -> Score:
        if not path.is_file():
            raise SheetError(f"File not found: {path}")
        suffix = path.suffix.lower()
        try:
            if suffix == ".pdf":
                return self._read_pdf(path, show_progress)
            if suffix == ".json":
                return load_score(path)
            if suffix in MUSICXML_SUFFIXES:
                return read_musicxml(path)
        except (
            ScannedPdfError,
            UnreadablePdfError,
            MusicXmlError,
            ScoreFormatError,
            OSError,
        ) as error:
            raise SheetError(str(error)) from error
        raise SheetError("Give me a sheet music .pdf, a MusicXML file or a converted .json song.")

    def close(self) -> None:
        self._picture_reader.close()
        if self._picture_lock.acquire(timeout=CLOSE_WAIT_SECONDS):
            self._picture_lock.release()

    def _read_pdf(self, path: Path, show_progress: Callable[[str], None]) -> Score:
        try:
            with PYMUPDF_LOCK:
                return read_vector_pdf(path)
        except UnsupportedSheetError:
            return replace(self._read_picture(path, show_progress), title=path.stem)

    def _read_picture(self, path: Path, show_progress: Callable[[str], None]) -> Score:
        saved = self._cache.load(path)
        if saved is not None:
            return saved
        if self._picture_lock.locked():
            show_progress("This sheet is a picture. Waiting for another picture to finish...")
        with self._picture_lock:
            saved = self._cache.load(path)
            if saved is not None:
                return saved
            score = self._picture_reader.read(path, show_progress)
            self._cache.save(path, score)
            return score
