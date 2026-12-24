#stellovate

from __future__ import annotations

import os
import signal
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from threading import Lock, Timer

KEPT_OUTPUT_LINES = 200
STOP_WAIT_SECONDS = 5


class ProgramError(RuntimeError):
    pass


class ProgramRunner:
    """Run one hidden background program at a time and stop it on request."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._process: subprocess.Popen[str] | None = None
        self._is_closed = False

    def run(
        self,
        command: Sequence[str | Path],
        timeout_seconds: float,
        on_line: Callable[[str], None] = lambda _line: None,
        environment: dict[str, str] | None = None,
    ) -> list[str]:
        process = self._start(command, environment or {})
        timed_out: list[bool] = []

        def stop_late_program() -> None:
            timed_out.append(True)
            _stop_program(process)

        timer = Timer(timeout_seconds, stop_late_program)
        timer.start()
        lines: list[str] = []
        try:
            for line in process.stdout or ():
                text = line.strip()
                if text:
                    lines = [*lines[1 - KEPT_OUTPUT_LINES :], text]
                    on_line(text)
            exit_code = process.wait()
        finally:
            timer.cancel()
            _stop_program(process)
            if process.stdout is not None:
                process.stdout.close()
        if self._is_closed:
            raise ProgramError("Reading was stopped.")
        if timed_out:
            raise ProgramError(f"It did not finish within {timeout_seconds / 60:.0f} minutes.")
        if exit_code != 0:
            raise ProgramError(lines[-1] if lines else f"It stopped with code {exit_code}.")
        return lines

    def close(self) -> None:
        with self._lock:
            self._is_closed = True
            process = self._process
        if process is not None:
            _stop_program(process)

    def _start(
        self,
        command: Sequence[str | Path],
        environment: dict[str, str],
    ) -> subprocess.Popen[str]:
        with self._lock:
            if self._is_closed:
                raise ProgramError("Reading was stopped.")
            try:
                self._process = subprocess.Popen(
                    command,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    env={
                        **os.environ,
                        **environment,
                    },
                    creationflags=_creation_flags(),
                    start_new_session=sys.platform != "win32",
                )
            except OSError as error:
                raise ProgramError(f"It could not be started: {error}") from error
            return self._process


def _creation_flags() -> int:
    if sys.platform == "win32":
        return subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
    return 0


def _stop_program(process: subprocess.Popen[str]) -> None:
    if process.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(process.pid)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
            check=False,
        )
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            return
    try:
        process.wait(STOP_WAIT_SECONDS)
    except subprocess.TimeoutExpired:
        process.kill()
