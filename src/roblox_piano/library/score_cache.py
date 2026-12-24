#stellovate

from __future__ import annotations

import os
from contextlib import suppress
from hashlib import sha256
from pathlib import Path

from roblox_piano.score.model import Score
from roblox_piano.score.storage import ScoreFormatError, load_score, save_score


class ScoreCache:
    """Keep finished songs on disk, found again by the content of their sheet."""

    def __init__(self, folder: Path, reader_version: int) -> None:
        self._folder = folder
        self._reader_version = reader_version

    def load(self, sheet: Path) -> Score | None:
        try:
            return load_score(self._path_for(sheet))
        except (ScoreFormatError, OSError):
            return None

    def save(self, sheet: Path, score: Score) -> None:
        path = self._path_for(sheet)
        unfinished = path.with_suffix(".tmp")
        with suppress(OSError):
            self._folder.mkdir(parents=True, exist_ok=True)
            save_score(score, unfinished)
            os.replace(unfinished, path)

    def _path_for(self, sheet: Path) -> Path:
        digest = sha256(sheet.read_bytes()).hexdigest()
        return self._folder / f"{digest}-v{self._reader_version}.json"
