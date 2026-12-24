#stellovate

import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from roblox_piano.library import sheet_loader
from roblox_piano.score.model import Score


def test_pdfs_are_read_one_at_a_time(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    active_reads: list[Path] = []
    overlaps: list[int] = []

    def read_vector_pdf(path: Path) -> Score:
        active_reads.append(path)
        overlaps.append(len(active_reads))
        time.sleep(0.02)
        active_reads.remove(path)
        return Score(path.stem, (), ())

    monkeypatch.setattr(sheet_loader, "read_vector_pdf", read_vector_pdf)
    paths = [tmp_path / f"{name}.pdf" for name in "abc"]
    for path in paths:
        path.touch()
    with ThreadPoolExecutor() as pool:
        scores = list(pool.map(sheet_loader.load_sheet, paths))
    assert [score.title for score in scores] == ["a", "b", "c"]
    assert max(overlaps) == 1
