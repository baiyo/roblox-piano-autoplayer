#stellovate

from __future__ import annotations

import os
import shutil
import subprocess
import sysconfig
import tempfile
from dataclasses import replace
from pathlib import Path

from roblox_piano.score.model import Score
from roblox_piano.score.musicxml import MusicXmlError, read_musicxml

ENGINE_NAME = "homr"
ENGINE_TIMEOUT_SECONDS = 1800
ERROR_DETAIL_CHARACTERS = 500
INSTALL_HINT = (
    "This PDF is a scan or a photo, and reading those needs the free add-on homr. "
    'Install it with Python 3.11 or newer: pip install "homr[cpu]" '
    "(it downloads about 100 MB of extra files the first time it runs), then try again."
)


class ScannedPdfError(RuntimeError):
    pass


class EngineNotInstalledError(ScannedPdfError):
    pass


def read_scanned_pdf(path: Path) -> Score:
    """Read a scanned or photographed sheet with the optional homr engine."""
    if not path.is_file():
        raise ScannedPdfError(f"There is no file at {path}.")
    engine = _find_engine()

    with tempfile.TemporaryDirectory(
        prefix="roblox-piano-",
        ignore_cleanup_errors=True,
    ) as folder:
        sheet = Path(folder) / "sheet.pdf"
        shutil.copyfile(path, sheet)
        _run_engine(engine, sheet)
        result = sheet.with_suffix(".musicxml")
        if not result.is_file():
            raise ScannedPdfError(f"homr found no music in {path.name}.")
        try:
            score = read_musicxml(result)
        except MusicXmlError as error:
            raise ScannedPdfError(f"homr could not make sense of {path.name}: {error}") from error
    return replace(score, title=path.stem)


def _find_engine() -> str:
    engine = shutil.which(ENGINE_NAME, path=sysconfig.get_path("scripts"))
    engine = engine or shutil.which(ENGINE_NAME)
    if engine is None:
        raise EngineNotInstalledError(INSTALL_HINT)
    return engine


def _run_engine(engine: str, sheet: Path) -> None:
    log_path = sheet.with_suffix(".log")
    environment = {
        **os.environ,
        "PYTHONUTF8": "1",
    }
    try:
        with log_path.open("wb") as log:
            completed = subprocess.run(
                [engine, "--no-title", str(sheet)],
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                env=environment,
                timeout=ENGINE_TIMEOUT_SECONDS,
                check=False,
            )
    except subprocess.TimeoutExpired as error:
        minutes = ENGINE_TIMEOUT_SECONDS // 60
        raise ScannedPdfError(f"homr did not finish within {minutes} minutes.") from error
    except OSError as error:
        raise ScannedPdfError(f"homr could not be started: {error}") from error
    if completed.returncode != 0:
        detail = log_path.read_text(encoding="utf-8", errors="replace").strip()
        raise ScannedPdfError(f"homr could not read this PDF: {detail[-ERROR_DETAIL_CHARACTERS:]}")
