#stellovate

from __future__ import annotations

import sys
import sysconfig
from collections.abc import Callable, Sequence
from pathlib import Path

from roblox_piano.recognition.errors import ScannedPdfError
from roblox_piano.recognition.program_runner import ProgramError, ProgramRunner

ENGINE_PACKAGE = "homr[cpu]==1.0.0"
ENGINE_PYTHON_VERSION = "3.13"
INSTALLER_PACKAGE = "uv==0.14.0"
STEP_TIMEOUT_SECONDS = 1800
SETUP_STEPS = 4
DEFAULT_ENGINE_FOLDER = Path(sys.prefix) / "picture-reader"


class PictureEngine:
    """Keep homr in its own Python, because it can't run on the newest Python versions."""

    def __init__(self, runner: ProgramRunner, folder: Path = DEFAULT_ENGINE_FOLDER) -> None:
        self._runner = runner
        self._folder = folder
        self._marker = folder / "installed.txt"

    def install_if_missing(self, show_progress: Callable[[str], None]) -> None:
        if self._is_installed():
            return
        try:
            for number, step in enumerate(self._setup_commands(), start=1):
                show_progress(
                    "This sheet is a picture. Setting up the picture reader (first time only), "
                    f"step {number} of {SETUP_STEPS}. This can take a few minutes..."
                )
                self._runner.run(step, STEP_TIMEOUT_SECONDS, environment=self._setup_environment())
            self._marker.write_text(ENGINE_PACKAGE, encoding="utf-8")
        except (ProgramError, OSError) as error:
            raise ScannedPdfError(
                "The picture reader could not be set up. Check your internet connection, "
                f"then pick the song again. ({error})"
            ) from error

    def run_module(
        self,
        module: str,
        arguments: Sequence[str | Path],
        on_line: Callable[[str], None],
    ) -> None:
        command = [*self._python(), "-m", module, *arguments]
        self._runner.run(command, STEP_TIMEOUT_SECONDS, on_line)

    def run_script(self, script: Path, arguments: Sequence[str | Path]) -> list[str]:
        return self._runner.run([*self._python(), script, *arguments], STEP_TIMEOUT_SECONDS)

    def _is_installed(self) -> bool:
        try:
            return self._marker.read_text(encoding="utf-8") == ENGINE_PACKAGE
        except (OSError, UnicodeDecodeError):
            return False

    def _python(self) -> list[str | Path]:
        is_windows = sys.platform == "win32"
        program = Path("Scripts", "python.exe") if is_windows else Path("bin", "python")
        return [self._folder / program, "-I", "-X", "utf8"]

    def _setup_environment(self) -> dict[str, str]:
        return {
            "UV_NO_CACHE": "1",
            "UV_PYTHON_INSTALL_DIR": str(self._folder.with_name("picture-reader-python")),
        }

    def _setup_commands(self) -> tuple[list[str | Path], ...]:
        scripts = Path(sysconfig.get_path("scripts"))
        installer = scripts / ("uv.exe" if sys.platform == "win32" else "uv")
        pip = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--quiet"]
        create: list[str | Path] = [
            installer,
            "venv",
            "--clear",
            "--python",
            ENGINE_PYTHON_VERSION,
            self._folder,
        ]
        return (
            [*pip, INSTALLER_PACKAGE],
            create,
            [
                installer,
                "pip",
                "install",
                "--only-binary",
                ":all:",
                "--python",
                self._folder,
                ENGINE_PACKAGE,
            ],
            [*self._python(), "-m", "homr.main", "--init", "--no-title"],
        )
