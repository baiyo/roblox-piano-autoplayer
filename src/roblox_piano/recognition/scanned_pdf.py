#stellovate

from __future__ import annotations

import re
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from roblox_piano.recognition.errors import ScannedPdfError
from roblox_piano.recognition.picture_engine import PictureEngine
from roblox_piano.recognition.picture_tempo import read_picture_tempo
from roblox_piano.recognition.program_runner import ProgramError, ProgramRunner
from roblox_piano.score.model import Score
from roblox_piano.score.musicxml import MusicXmlError, read_musicxml

PICTURE_READER_VERSION = 1
ENGINE_MODULE = "homr.main"
DEFAULT_BPM = 120
PAGE_COUNT_LINE = re.compile(r"Merging (\d+) files:")
PAGE_START_LINE = re.compile(r"Processing .*\.png$")
NO_TEMPO_WARNING = (
    f"No tempo could be read from this picture, so it plays at {DEFAULT_BPM} BPM. "
    "Use the speed slider if that sounds wrong."
)


class PageCounter:
    """Turn the engine's log into page numbers."""

    def __init__(self, show_progress: Callable[[str], None]) -> None:
        self._show_progress = show_progress
        self._page_count = 0
        self._page = 0

    def read_line(self, line: str) -> None:
        count = PAGE_COUNT_LINE.match(line)
        if count is not None:
            self._page_count = int(count.group(1))
        elif PAGE_START_LINE.match(line) and self._page < self._page_count:
            self._page += 1
            self._show_progress(
                f"This sheet is a picture. Reading page {self._page} of {self._page_count}..."
            )


class PictureReader:
    """Read a scanned or photographed sheet with homr."""

    def __init__(self) -> None:
        self._runner = ProgramRunner()
        self._engine = PictureEngine(self._runner)

    def read(self, path: Path, show_progress: Callable[[str], None]) -> Score:
        self._engine.install_if_missing(show_progress)
        show_progress("This sheet is a picture. Reading it takes about a minute per page...")
        with tempfile.TemporaryDirectory(
            prefix="roblox-piano-",
            ignore_cleanup_errors=True,
        ) as folder:
            sheet = Path(folder) / "sheet.pdf"
            shutil.copyfile(path, sheet)
            bpm = read_picture_tempo(self._engine, sheet)
            score = self._read_notes(sheet, path.name, bpm or DEFAULT_BPM, show_progress)
        warnings = score.warnings if bpm is not None else (NO_TEMPO_WARNING, *score.warnings)
        return replace(score, title=path.stem, warnings=warnings)

    def close(self) -> None:
        self._runner.close()

    def _read_notes(
        self,
        sheet: Path,
        name: str,
        bpm: int,
        show_progress: Callable[[str], None],
    ) -> Score:
        arguments = ["--no-title", "--output-metronome", str(bpm), str(sheet)]
        try:
            self._engine.run_module(ENGINE_MODULE, arguments, PageCounter(show_progress).read_line)
            return read_musicxml(sheet.with_suffix(".musicxml"))
        except (ProgramError, MusicXmlError, OSError) as error:
            raise ScannedPdfError(f"No music could be read from {name}. ({error})") from error
