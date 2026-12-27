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
from roblox_piano.recognition.tempo_guess import USUAL_BPM, guess_bpm
from roblox_piano.score.model import Score, TempoChange
from roblox_piano.score.musicxml import read_musicxml
from roblox_piano.score.musicxml_values import MusicXmlError

PICTURE_READER_VERSION = 5
READING_SCRIPT = Path(__file__).with_name("engine") / "read_sheet.py"
PAGE_COUNT_LINE = re.compile(r"Merging (\d+) files:")
PAGE_START_LINE = re.compile(r"Processing .*\.png$")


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
            score = self._read_notes(sheet, path.name, bpm or USUAL_BPM, show_progress)
        if bpm is None:
            score = _with_guessed_tempo(score)
        return replace(score, title=path.stem)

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
            self._engine.run_script(
                READING_SCRIPT, arguments, PageCounter(show_progress).read_line
            )
            return read_musicxml(sheet.with_suffix(".musicxml"), is_scan=True)
        except (ProgramError, MusicXmlError, OSError) as error:
            raise ScannedPdfError(f"No music could be read from {name}. ({error})") from error


def _with_guessed_tempo(score: Score) -> Score:
    bpm = guess_bpm(score.notes)
    warning = (
        f"No tempo could be read from this picture, so it plays at {bpm} BPM. "
        "Use the speed slider if that sounds wrong."
    )
    return replace(
        score,
        tempo_changes=(TempoChange(0.0, float(bpm)),),
        warnings=(warning, *score.warnings),
    )
