#stellovate

from __future__ import annotations

from pathlib import Path

from roblox_piano.library.sheet_loader import SHEET_SUFFIXES


class SongFolder:
    def __init__(self, path: Path) -> None:
        self.path = path.resolve()
        self.path.mkdir(parents=True, exist_ok=True)

    def find_songs(self, search_text: str = "") -> tuple[Path, ...]:
        wanted = search_text.strip().casefold()
        songs = [
            path
            for path in self.path.rglob("*")
            if path.suffix.lower() in SHEET_SUFFIXES
            and wanted in path.stem.casefold()
            and path.is_file()
        ]
        return tuple(sorted(songs, key=lambda path: path.stem.casefold()))
