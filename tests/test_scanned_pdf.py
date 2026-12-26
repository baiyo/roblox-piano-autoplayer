#stellovate

from __future__ import annotations

import json
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from threading import Thread

import pytest

from roblox_piano.recognition import scanned_pdf
from roblox_piano.recognition.errors import ScannedPdfError
from roblox_piano.recognition.picture_engine import ENGINE_PACKAGE, PictureEngine
from roblox_piano.recognition.picture_tempo import tempo_from_texts
from roblox_piano.recognition.program_runner import ProgramError, ProgramRunner
from roblox_piano.recognition.scanned_pdf import PictureReader
from roblox_piano.recognition.tempo_guess import guess_bpm
from roblox_piano.score.model import Note

MUSICXML = (
    "<score-partwise><part><measure><attributes><divisions>1</divisions></attributes>"
    "<note><pitch><step>C</step><octave>4</octave></pitch><duration>4</duration></note>"
    "</measure></part></score-partwise>"
)
QUARTER = (
    "......#.........",
    "......#.........",
    "......#..#####..",
    "......#.........",
    "......#..#####..",
    "......#.........",
    "......#.........",
    "......#.........",
    "..#####.........",
    ".######.........",
    ".######.........",
    "..####..........",
)
HALF = (*QUARTER[:9], ".#....#.........", ".#....#.........", QUARTER[11])
EIGHTH = (QUARTER[0], "......##........", "......####......", *QUARTER[3:])
DOTTED = tuple(
    f"{row[:7]}{'.###' if number in (9, 10) else '....'}{row[7:]}"
    for number, row in enumerate(QUARTER)
)


class FakeRunner(ProgramRunner):
    def __init__(self, failing_step: int | None = None) -> None:
        super().__init__()
        self.commands: list[list[str]] = []
        self.failing_step = failing_step

    def run(
        self,
        command: Sequence[str | Path],
        timeout_seconds: float,
        on_line: Callable[[str], None] = lambda _line: None,
        environment: dict[str, str] | None = None,
    ) -> list[str]:
        self.commands.append([str(part) for part in command])
        if len(self.commands) == self.failing_step:
            raise ProgramError("no network")
        if "venv" in command:
            Path(command[-1]).mkdir(parents=True)
        return []


def test_sets_up_the_engine_once(tmp_path: Path) -> None:
    runner = FakeRunner()
    engine = PictureEngine(runner, tmp_path / "engine")
    progress: list[str] = []
    engine.install_if_missing(progress.append)
    engine.install_if_missing(progress.append)
    assert len(runner.commands) == len(progress) == 4
    assert ENGINE_PACKAGE in runner.commands[2]
    assert "first time only" in progress[0]


def test_failed_setup_is_explained_and_tried_again(tmp_path: Path) -> None:
    runner = FakeRunner(failing_step=3)
    engine = PictureEngine(runner, tmp_path / "engine")
    with pytest.raises(ScannedPdfError, match="internet connection.*no network"):
        engine.install_if_missing(lambda _text: None)
    (tmp_path / "engine").rmdir()
    engine.install_if_missing(lambda _text: None)
    assert len(runner.commands) == 7


@pytest.fixture
def scan(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(PictureEngine, "install_if_missing", lambda *_arguments: None)
    path = tmp_path / "My song.pdf"
    path.write_bytes(b"%PDF-1.4")
    return path


@pytest.mark.parametrize("bpm", [None, 96])
def test_reads_a_picture_page_by_page(
    scan: Path,
    monkeypatch: pytest.MonkeyPatch,
    bpm: int | None,
) -> None:
    arguments_seen: list[str] = []

    def run_script(
        _engine: PictureEngine,
        _script: Path,
        arguments: list[str],
        on_line: Callable[[str], None],
    ) -> None:
        arguments_seen.extend(arguments)
        for line in ("Merging 2 files: []", "Processing a.png", "Finished a.png", "Processing b.png"):
            on_line(line)
        Path(arguments[-1]).with_suffix(".musicxml").write_text(MUSICXML, encoding="utf-8")

    monkeypatch.setattr(PictureEngine, "run_script", run_script)
    monkeypatch.setattr(scanned_pdf, "read_picture_tempo", lambda *_arguments: bpm)
    progress: list[str] = []
    score = PictureReader().read(scan, progress.append)
    assert score.title == "My song"
    assert [note.midi_pitch for note in score.notes] == [60]
    assert [text.partition("Reading page ")[2] for text in progress[-2:]] == [
        "1 of 2...",
        "2 of 2...",
    ]
    assert str(bpm or 120) in arguments_seen
    assert any("speed slider" in warning for warning in score.warnings) == (bpm is None)
    assert not Path(arguments_seen[-1]).parent.exists()


@pytest.mark.parametrize(
    "error",
    [ProgramError("No staffs found on any page"), None],
)
def test_reports_a_picture_without_music(
    scan: Path,
    monkeypatch: pytest.MonkeyPatch,
    error: ProgramError | None,
) -> None:
    def run_script(*_arguments: object) -> None:
        if error is not None:
            raise error

    monkeypatch.setattr(PictureEngine, "run_script", run_script)
    monkeypatch.setattr(scanned_pdf, "read_picture_tempo", lambda *_arguments: None)
    with pytest.raises(ScannedPdfError, match="No music could be read from My song.pdf"):
        PictureReader().read(scan, lambda _text: None)


def _texts(text: str, ink: Sequence[str], certainty: float = 0.99) -> str:
    render = [
        {
            "text": text,
            "certainty": certainty,
            "ink": list(ink),
        }
    ]
    return json.dumps([render, render])


def test_reads_a_printed_quarter_note_tempo() -> None:
    assert tempo_from_texts(_texts("J=125", QUARTER)) == 125
    assert tempo_from_texts(_texts("Moderato (J = 96)", QUARTER)) == 96
    assert tempo_from_texts(_texts("J = 120 Swing", QUARTER)) == 120


@pytest.mark.parametrize(
    "document",
    [
        _texts("J=125", HALF),
        _texts("J=125", EIGHTH),
        _texts("J.=125", DOTTED),
        _texts("J=125", QUARTER, certainty=0.6),
        _texts("J=12", QUARTER),
        _texts("J=1250", QUARTER),
        json.dumps([[], []]),
        json.dumps([json.loads(_texts(text, QUARTER))[0] for text in ("J=125", "J=126")]),
    ],
    ids=["half", "eighth", "dotted", "unsure", "too slow", "too many digits", "none", "disagree"],
)
def test_ignores_an_uncertain_tempo(document: str) -> None:
    assert tempo_from_texts(document) is None


def test_closing_stops_the_running_program() -> None:
    runner = ProgramRunner()
    lines: list[str] = []
    errors: list[ProgramError] = []

    def run() -> None:
        try:
            script = "import time; print('ready', flush=True); time.sleep(60)"
            runner.run([sys.executable, "-c", script], 60, lines.append)
        except ProgramError as error:
            errors.append(error)

    thread = Thread(target=run)
    thread.start()
    deadline = time.monotonic() + 10
    while not lines and time.monotonic() < deadline:
        time.sleep(0.01)
    runner.close()
    thread.join(10)
    assert not thread.is_alive()
    assert "stopped" in str(errors[0])
    with pytest.raises(ProgramError, match="stopped"):
        runner.run([sys.executable, "-c", ""], 60)


def test_reports_slow_failing_and_missing_programs() -> None:
    runner = ProgramRunner()
    with pytest.raises(ProgramError, match="did not finish"):
        runner.run([sys.executable, "-c", "import time; time.sleep(60)"], 0.1)
    with pytest.raises(ProgramError, match="broken"):
        runner.run([sys.executable, "-c", "raise SystemExit('broken')"], 60)
    with pytest.raises(ProgramError, match="could not be started"):
        runner.run(["no-such-program-here"], 60)


@pytest.mark.parametrize(
    ("notes_per_beat", "bpm"),
    [(4, 120), (6, 120), (8, 60)],
)
def test_guesses_a_slow_tempo_for_very_short_notes(notes_per_beat: int, bpm: int) -> None:
    quarters = [Note(float(beat), 60, 1.0) for beat in range(30)]
    run = [
        Note(30 + step / notes_per_beat, 62, 1 / notes_per_beat)
        for step in range(3 * notes_per_beat)
    ]
    assert guess_bpm([*quarters, *run]) == bpm


def test_one_ornament_does_not_slow_the_song() -> None:
    quarters = [Note(float(beat), 60, 1.0) for beat in range(40)]
    ornament = [Note(40 + step / 8, 62, 0.125) for step in range(8)]
    assert guess_bpm([*quarters, *ornament]) == 120
