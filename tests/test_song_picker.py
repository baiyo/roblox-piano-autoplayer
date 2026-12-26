#stellovate

from __future__ import annotations

import time
import tkinter as tk
from collections.abc import Callable, Iterator
from pathlib import Path
from threading import Event

import pytest

from roblox_piano.gui.song_picker import SongPicker
from roblox_piano.gui.theme import load_theme
from roblox_piano.library.sheet_loader import SheetLoader
from roblox_piano.library.song_folder import SongFolder
from roblox_piano.score.model import Score


class SlowLoader(SheetLoader):
    def __init__(self, folder: Path) -> None:
        super().__init__(folder)
        self.loads: list[str] = []
        self.can_finish = Event()
        self.is_closed = False

    def load(self, path: Path, show_progress: Callable[[str], None]) -> Score:
        self.loads.append(path.stem)
        if path.stem == "a scan":
            show_progress("Reading page 1 of 2...")
            self.can_finish.wait(10)
        return Score(path.stem, (), ())

    def close(self) -> None:
        self.is_closed = True
        self.can_finish.set()


@pytest.fixture
def root() -> Iterator[tk.Tk]:
    try:
        window = tk.Tk()
    except tk.TclError:
        pytest.skip("There is no screen.")
    yield window


def wait_for(root: tk.Tk, is_done: Callable[[], bool]) -> None:
    deadline = time.monotonic() + 5
    while not is_done():
        assert time.monotonic() < deadline
        root.update()
        time.sleep(0.01)


def test_a_slow_scan_blocks_nothing_and_is_read_once(root: tk.Tk, tmp_path: Path) -> None:
    for name in ("a scan", "b song"):
        (tmp_path / f"{name}.pdf").touch()
    loader = SlowLoader(tmp_path / "cache")
    picker = SongPicker(root, SongFolder(tmp_path), load_theme(), tmp_path / "spots.json", loader)

    def select(index: int) -> None:
        picker._song_list.selection_clear(0, "end")
        picker._song_list.selection_set(index)
        picker._load_selected_song()

    select(0)
    wait_for(root, lambda: "page 1 of 2" in picker._status.get())
    select(1)
    wait_for(root, lambda: "no notes" in picker._status.get())
    select(0)
    assert "page 1 of 2" in picker._status.get()
    loader.can_finish.set()
    wait_for(root, lambda: "no notes" in picker._status.get())
    assert loader.loads == ["a scan", "b song"]
    picker._close()
    assert loader.is_closed


def test_window_keeps_updating_after_an_action_fails(root: tk.Tk, tmp_path: Path) -> None:
    errors: list[str] = []
    root.report_callback_exception = lambda _kind, error, _trace: errors.append(str(error))
    loader = SlowLoader(tmp_path / "cache")
    picker = SongPicker(root, SongFolder(tmp_path), load_theme(), tmp_path / "spots.json", loader)

    def fail() -> None:
        raise RuntimeError("broken action")

    picker._actions.put(fail)
    picker._show_status_later("still here")
    wait_for(root, lambda: picker._status.get() == "still here")
    assert errors == ["broken action"]
    picker._close()
