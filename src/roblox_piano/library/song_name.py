#stellovate

from __future__ import annotations

import re
from dataclasses import dataclass

CREDIT_SEPARATOR = " - "
QUOTES = "\"“”"


@dataclass(frozen=True)
class SongName:
    title: str
    credit: str


def parse_song_name(file_stem: str) -> SongName:
    """Split names such as MuseScore's "Composer_Arranger - Title" for display."""
    credit, separator, title = file_stem.rpartition(CREDIT_SEPARATOR)
    clean_title = _restore_punctuation(title).strip(QUOTES)
    if not separator or not clean_title:
        return SongName(_restore_punctuation(file_stem) or file_stem, "")
    return SongName(clean_title, _restore_punctuation(credit))


def _restore_punctuation(text: str) -> str:
    text = text.strip()
    if " " not in text:
        return text.replace("_", " ").strip()
    text = re.sub(r"(?<=\S)_ ", ": ", text)
    text = re.sub(r"\s*_\s*(?=\()", " ", text)
    return re.sub(r"\s*_\s*", ", ", text).strip(", ")
