#stellovate

from __future__ import annotations

from pathlib import Path

from roblox_piano.library.sheet_loader import SHEET_SUFFIXES
from roblox_piano.library.song_name import parse_song_name


class SongFolder:
    def __init__(self, path: Path) -> None:
        self.path = path.resolve()
        self.path.mkdir(parents=True, exist_ok=True)

    def find_songs(self, search_text: str = "") -> tuple[Path, ...]:
        words = search_text.casefold().split()
        songs = [
            path
            for path in self.path.rglob("*")
            if path.suffix.lower() in SHEET_SUFFIXES
            and all(word in path.stem.casefold() for word in words)
            and path.is_file()
        ]
        return tuple(sorted(songs, key=_sort_key))


def _sort_key(song: Path) -> tuple[str, str]:
    return parse_song_name(song.stem).title.casefold(), song.stem.casefold()
