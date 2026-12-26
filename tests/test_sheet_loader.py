#stellovate

from __future__ import annotations

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pymupdf
import pytest

from roblox_piano.library import sheet_loader
from roblox_piano.library.sheet_loader import SheetError, SheetLoader
from roblox_piano.recognition.errors import UnsupportedSheetError
from roblox_piano.recognition.scanned_pdf import PictureReader
from roblox_piano.score.model import Note, Score, TempoChange


def ignore_progress(_message: str) -> None:
    pass


@pytest.fixture
def picture_reads(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    reads: list[Path] = []

    def read_vector_pdf(path: Path) -> Score:
        raise UnsupportedSheetError("This PDF is a picture.")

    def read(_reader: PictureReader, path: Path, _progress: Callable[[str], None]) -> Score:
        reads.append(path)
        time.sleep(0.05)
        return Score(path.stem, (Note(0.0, 60, 1.0),), (TempoChange(0.0, 90.0),))

    monkeypatch.setattr(sheet_loader, "read_vector_pdf", read_vector_pdf)
    monkeypatch.setattr(PictureReader, "read", read)
    return reads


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
    loader = SheetLoader(tmp_path / "cache")
    with ThreadPoolExecutor() as pool:
        scores = list(pool.map(lambda path: loader.load(path, ignore_progress), paths))
    assert [score.title for score in scores] == ["a", "b", "c"]
    assert max(overlaps) == 1


def test_a_picture_is_read_once_even_after_a_restart(
    tmp_path: Path,
    picture_reads: list[Path],
) -> None:
    first, renamed = tmp_path / "first.pdf", tmp_path / "renamed.pdf"
    first.write_bytes(b"same picture")
    renamed.write_bytes(b"same picture")
    loader = SheetLoader(tmp_path / "cache")
    with ThreadPoolExecutor() as pool:
        scores = list(pool.map(lambda path: loader.load(path, ignore_progress), (first, renamed)))
    assert sorted(score.title for score in scores) == ["first", "renamed"]
    assert SheetLoader(tmp_path / "cache").load(first, ignore_progress) == scores[0]
    assert len(picture_reads) == 1


def test_a_changed_picture_or_broken_cache_is_read_again(
    tmp_path: Path,
    picture_reads: list[Path],
) -> None:
    path = tmp_path / "song.pdf"
    path.write_bytes(b"old")
    loader = SheetLoader(tmp_path / "cache")
    loader.load(path, ignore_progress)
    path.write_bytes(b"new")
    loader.load(path, ignore_progress)
    for saved in (tmp_path / "cache").iterdir():
        saved.write_text("{broken", encoding="utf-8")
    assert loader.load(path, ignore_progress).notes
    assert len(picture_reads) == 3


def test_a_cache_that_cannot_be_written_does_not_lose_the_song(
    tmp_path: Path,
    picture_reads: list[Path],
) -> None:
    path = tmp_path / "song.pdf"
    path.write_bytes(b"picture")
    (tmp_path / "cache").write_text("in the way", encoding="utf-8")
    assert SheetLoader(tmp_path / "cache").load(path, ignore_progress).notes
    assert picture_reads == [path]


@pytest.mark.parametrize("kind", ["damaged", "locked", "text"])
def test_a_pdf_without_readable_music_does_not_start_the_picture_reader(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    kind: str,
) -> None:
    path = tmp_path / "song.pdf"
    if kind == "damaged":
        path.write_bytes(b"not a pdf")
    else:
        locked = {"encryption": pymupdf.PDF_ENCRYPT_AES_256, "user_pw": "a", "owner_pw": "b"}
        with pymupdf.open() as document:
            document.new_page().insert_text((72, 72), "Shopping list")
            document.save(path, **(locked if kind == "locked" else {}))
    started: list[Path] = []

    def read(_reader: PictureReader, sheet: Path, _progress: Callable[[str], None]) -> Score:
        started.append(sheet)
        return Score("song", (Note(0, 60, 1),), (TempoChange(0, 120),))

    monkeypatch.setattr(PictureReader, "read", read)
    with pytest.raises(SheetError, match="song.pdf"):
        SheetLoader(tmp_path / "cache").load(path, ignore_progress)
    assert not started


def draw_sheet(page: pymupdf.Page) -> None:
    for line in range(5):
        page.draw_line((72, 200 + 6 * line), (500, 200 + 6 * line), width=0.6)
    for x in (72, 500):
        page.draw_line((x, 200), (x, 224), width=0.8)
    for x in (120, 200, 280, 360):
        page.draw_oval(pymupdf.Rect(x, 209, x + 7.5, 215), color=None, fill=(0, 0, 0))
        page.draw_line((x + 7.2, 212), (x + 7.2, 191), width=0.7)


def test_a_picture_cover_does_not_hide_the_drawn_pages(tmp_path: Path) -> None:
    drawn, with_cover = tmp_path / "drawn.pdf", tmp_path / "cover.pdf"
    pixels = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, 20, 20), False)
    pixels.clear_with(200)
    with pymupdf.open() as document:
        draw_sheet(document.new_page())
        document.save(drawn)
        cover = document.new_page(0)
        cover.insert_image(cover.rect, pixmap=pixels)
        document.save(with_cover)
    loader = SheetLoader(tmp_path / "cache")
    score = loader.load(with_cover, ignore_progress)
    assert len(score.notes) == 4
    assert score.notes == loader.load(drawn, ignore_progress).notes
    assert "Page 1 is a picture and was skipped." in score.warnings


def test_a_picture_after_drawn_music_sends_the_whole_song_to_the_picture_reader(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "song.pdf"
    pixels = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, 20, 20), False)
    pixels.clear_with(200)
    with pymupdf.open() as document:
        draw_sheet(document.new_page())
        scan = document.new_page()
        scan.insert_image(scan.rect, pixmap=pixels)
        document.save(path)
    whole_song = Score("song", (Note(0, 60, 1),), (TempoChange(0, 120),))
    monkeypatch.setattr(PictureReader, "read", lambda *_: whole_song)
    assert SheetLoader(tmp_path / "cache").load(path, ignore_progress).notes == whole_song.notes
