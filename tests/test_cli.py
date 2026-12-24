#stellovate

from __future__ import annotations

from pathlib import Path

import pytest

from roblox_piano.cli import main
from roblox_piano.library import sheet_loader
from roblox_piano.recognition.errors import ScannedPdfError, UnsupportedSheetError
from roblox_piano.recognition.scanned_pdf import PictureReader
from roblox_piano.score.model import Note, Score, TempoChange
from roblox_piano.score.storage import load_score, save_score

SCORE = Score("Song", (Note(0.0, 61, 1.0),), (TempoChange(0.0, 60.0),), (0.0,), ("bar 1 is unclear",))


@pytest.fixture
def pdf_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    def read_vector_pdf(path: Path) -> Score:
        if path.stem == "scan":
            raise UnsupportedSheetError("This PDF is a scan.")
        return SCORE

    def read_picture(*_arguments: object) -> Score:
        raise ScannedPdfError("This PDF is a scan.")

    monkeypatch.setattr(sheet_loader, "read_vector_pdf", read_vector_pdf)
    monkeypatch.setattr(PictureReader, "read", read_picture)
    monkeypatch.chdir(tmp_path)
    path = tmp_path / "sheet.pdf"
    path.write_bytes(b"%PDF")
    return path


def test_dry_run_prints_keys_and_warnings(pdf_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["play", str(pdf_path), "--dry-run", "--humanise", "0"]) == 0
    output = capsys.readouterr().out
    assert "Warning: bar 1 is unclear" in output
    assert "0.000s  press    shift+t" in output
    assert "1.000s  release  shift+t" in output


def test_play_asks_for_a_file(
    pdf_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("builtins.input", lambda _: f'"{pdf_path}"')
    assert main(["play", "--dry-run"]) == 0
    assert "shift+t" in capsys.readouterr().out


def test_convert_writes_song_and_midi(pdf_path: Path, tmp_path: Path) -> None:
    song_path = tmp_path / "song.json"
    midi_path = tmp_path / "song.mid"
    assert main(["convert", str(pdf_path), "-o", str(song_path), "--midi", str(midi_path)]) == 0
    assert load_score(song_path) == SCORE
    assert midi_path.read_bytes().startswith(b"MThd")


def test_keys_reads_a_song_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    song_path = tmp_path / "song.json"
    save_score(SCORE, song_path)
    assert main(["keys", str(song_path)]) == 0
    assert capsys.readouterr().out.endswith("\nT\n")


def test_problems_are_reported_plainly(pdf_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    scan_path = pdf_path.with_name("scan.pdf")
    scan_path.write_bytes(b"%PDF")
    assert main(["play", str(scan_path)]) == 1
    assert "Error: This PDF is a scan." in capsys.readouterr().err
    assert main(["play", str(pdf_path.with_name("missing.pdf"))]) == 1
    assert main(["play", str(pdf_path.with_name("song.txt"))]) == 1


@pytest.mark.parametrize("speed", ["0", "nan", "9", "fast"])
def test_bad_speed_is_rejected(speed: str) -> None:
    with pytest.raises(SystemExit):
        main(["play", "x.json", "--speed", speed])
