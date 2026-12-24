#stellovate

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from roblox_piano.recognition import scanned_pdf
from roblox_piano.recognition.scanned_pdf import (
    EngineNotInstalledError,
    ScannedPdfError,
    read_scanned_pdf,
)

MUSICXML = (
    "<score-partwise><part><measure><attributes><divisions>1</divisions></attributes>"
    "<note><pitch><step>C</step><octave>4</octave></pitch><duration>4</duration></note>"
    "</measure></part></score-partwise>"
)


@pytest.fixture
def scan(tmp_path: Path) -> Path:
    path = tmp_path / "My song.pdf"
    path.write_bytes(b"%PDF-1.4")
    return path


@pytest.fixture
def installed_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(scanned_pdf, "_find_engine", lambda: "homr")


def test_explains_how_to_install_the_engine(scan: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("shutil.which", lambda *_arguments, **_options: None)
    with pytest.raises(EngineNotInstalledError, match="pip install"):
        read_scanned_pdf(scan)


@pytest.mark.usefixtures("installed_engine")
def test_reads_the_engine_result_and_cleans_up(
    scan: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    folders: list[Path] = []

    def fake_run(command: list[str], **_options: object) -> subprocess.CompletedProcess[bytes]:
        sheet = Path(command[-1])
        folders.append(sheet.parent)
        sheet.with_suffix(".musicxml").write_text(MUSICXML, encoding="utf-8")
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr("subprocess.run", fake_run)
    score = read_scanned_pdf(scan)
    assert score.title == "My song"
    assert [note.midi_pitch for note in score.notes] == [60]
    assert not folders[0].exists()


@pytest.mark.usefixtures("installed_engine")
@pytest.mark.parametrize(("exit_code", "message"), [(1, "could not read"), (0, "found no music")])
def test_reports_engine_failures(
    scan: Path,
    monkeypatch: pytest.MonkeyPatch,
    exit_code: int,
    message: str,
) -> None:
    def fake_run(command: list[str], **_options: object) -> subprocess.CompletedProcess[bytes]:
        return subprocess.CompletedProcess(command, exit_code)

    monkeypatch.setattr("subprocess.run", fake_run)
    with pytest.raises(ScannedPdfError, match=message):
        read_scanned_pdf(scan)


@pytest.mark.usefixtures("installed_engine")
def test_reports_a_timeout(scan: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run(command: list[str], **_options: object) -> subprocess.CompletedProcess[bytes]:
        raise subprocess.TimeoutExpired(command, 1)

    monkeypatch.setattr("subprocess.run", fake_run)
    with pytest.raises(ScannedPdfError, match="did not finish"):
        read_scanned_pdf(scan)


def test_reports_a_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ScannedPdfError, match="no file"):
        read_scanned_pdf(tmp_path / "missing.pdf")
