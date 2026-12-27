#stellovate

from __future__ import annotations

import time
import tkinter as tk
from collections.abc import Callable, Iterator
from pathlib import Path
from threading import Event

import pytest

from roblox_piano.gui import button_setup, playback_session
from roblox_piano.gui.player_panel import Transport
from roblox_piano.gui.song_picker import SongPicker
from roblox_piano.gui.theme import load_theme
from roblox_piano.library.sheet_loader import SheetLoader
from roblox_piano.library.song_folder import SongFolder
from roblox_piano.playback.interfaces import PlayerCommand
from roblox_piano.score.model import Note, Score, TempoChange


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


class SongLoader(SlowLoader):
    def load(self, path: Path, show_progress: Callable[[str], None]) -> Score:
        self.can_finish.wait(10)
        notes = tuple(Note(float(beat), 60 + beat % 12, 1.0) for beat in range(200))
        return Score(path.stem, notes, (TempoChange(0.0, 60.0),), warnings=("Check bar 3.",))


class FakeDesktop:
    is_roblox_focused = False

    def __init__(self, allow_any_window: bool) -> None:
        self.allow_any_window = allow_any_window

    def __enter__(self) -> FakeDesktop:
        return self

    def __exit__(self, *_: object) -> None:
        pass

    def poll_command(self) -> PlayerCommand | None:
        return None

    def is_target_focused(self) -> bool:
        return FakeDesktop.is_roblox_focused

    def send_inputs(self, inputs: object) -> None:
        pass

    def click_window(self, spot: object) -> bool:
        return True


@pytest.fixture
def picker(root: tk.Tk, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[SongPicker]:
    monkeypatch.setattr(playback_session, "WindowsDesktop", FakeDesktop)
    monkeypatch.setattr(playback_session, "FOCUS_DELAY_SECONDS", 0.0)
    monkeypatch.setattr(FakeDesktop, "is_roblox_focused", False)
    (tmp_path / "Composer - A Song.pdf").touch()
    loader = SongLoader(tmp_path / "cache")
    window = SongPicker(root, SongFolder(tmp_path), load_theme(), tmp_path / "spots.json", loader)
    yield window
    window._close()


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

    select = picker._song_list.select
    select(0)
    wait_for(root, lambda: "page 1 of 2" in picker._player.status.get())
    select(1)
    wait_for(root, lambda: "no notes" in picker._player.status.get())
    select(0)
    assert "page 1 of 2" in picker._player.status.get()
    loader.can_finish.set()
    wait_for(root, lambda: "no notes" in picker._player.status.get())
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
    wait_for(root, lambda: picker._player.status.get() == "still here")
    assert errors == ["broken action"]
    picker._close()


def start_playing(root: tk.Tk, picker: SongPicker) -> None:
    loader = picker._loader
    assert isinstance(loader, SongLoader)
    loader.can_finish.set()
    picker._song_list.select(0)
    picker._play()
    wait_for(root, lambda: picker._player._transport is Transport.WAITING)
    FakeDesktop.is_roblox_focused = True
    wait_for(root, lambda: picker._player._transport is Transport.PLAYING)


def test_play_pressed_during_reading_gets_ready_by_itself(
    root: tk.Tk,
    picker: SongPicker,
) -> None:
    loader = picker._loader
    assert isinstance(loader, SongLoader)
    picker._song_list.select(0)
    picker._player._play_button.invoke()
    wait_for(root, lambda: picker._player._transport is Transport.WAITING)
    assert picker._session is None
    loader.can_finish.set()
    wait_for(root, lambda: picker._session is not None and picker._session.is_waiting_to_play)
    assert picker._player._title.cget("text") == "A Song"
    assert "Now click your Roblox piano" in picker._player.status.get()


def test_cancel_during_reading_leaves_the_song_stopped(root: tk.Tk, picker: SongPicker) -> None:
    loader = picker._loader
    assert isinstance(loader, SongLoader)
    picker._song_list.select(0)
    picker._play()
    wait_for(root, lambda: picker._player._transport is Transport.WAITING)
    picker._player._play_button.invoke()
    loader.can_finish.set()
    wait_for(root, lambda: picker._session is not None)
    wait_for(root, lambda: picker._player._transport is Transport.STOPPED)
    assert picker._session is not None and not picker._session.is_waiting_to_play


def test_pause_click_that_takes_focus_from_roblox_does_not_start_the_song_again(
    root: tk.Tk,
    picker: SongPicker,
) -> None:
    start_playing(root, picker)
    button = picker._player._play_button
    FakeDesktop.is_roblox_focused = False
    wait_for(root, lambda: picker._player._transport is Transport.STOPPED)
    button.event_generate("<Enter>")
    button.event_generate("<ButtonPress-1>", x=5, y=5)
    button.event_generate("<ButtonRelease-1>", x=5, y=5)
    wait_for(root, lambda: "Paused. Press Play" in picker._player.status.get())
    assert picker._session is not None and not picker._session.is_waiting_to_play
    button.invoke()
    assert picker._session.is_waiting_to_play


def test_speed_change_keeps_the_place_in_the_song(root: tk.Tk, picker: SongPicker) -> None:
    start_playing(root, picker)
    session = picker._session
    assert session is not None
    session.seek(100.0)
    wait_for(root, lambda: session.position_seconds >= 100.0)
    FakeDesktop.is_roblox_focused = False
    wait_for(root, lambda: not session.is_playing)
    for _ in range(10):
        picker._shift_speed(-1)
    wait_for(root, lambda: picker._session is not session)
    wait_for(root, lambda: picker._session is not None and picker._session.position_seconds > 0)
    assert picker._session is not None
    assert picker._session.position_seconds == pytest.approx(session.position_seconds * 2)
    assert not picker._session.is_waiting_to_play


def test_piano_lights_up_only_while_playing(root: tk.Tk, picker: SongPicker) -> None:
    piano = picker._player._piano_keys
    start_playing(root, picker)
    wait_for(root, lambda: bool(piano._lit))
    FakeDesktop.is_roblox_focused = False
    wait_for(root, lambda: not piano._lit)


def test_buttons_wait_for_a_song(root: tk.Tk, picker: SongPicker) -> None:
    play, restart = picker._player._play_button, picker._player._restart_button
    assert play.instate(["disabled"]) and restart.instate(["disabled"])
    loader = picker._loader
    assert isinstance(loader, SongLoader)
    picker._song_list.select(0)
    assert play.instate(["!disabled"]) and restart.instate(["disabled"])
    loader.can_finish.set()
    wait_for(root, lambda: restart.instate(["!disabled"]))


def test_every_control_reaches_the_player(root: tk.Tk, picker: SongPicker) -> None:
    start_playing(root, picker)
    FakeDesktop.is_roblox_focused = False
    wait_for(root, lambda: picker._player._transport is Transport.STOPPED)
    for _ in range(3):
        picker._piano.shift_transposition(-1)
    wait_for(root, lambda: picker._transposition.get() == "-3")
    for _ in range(60):
        picker._shift_speed(1)
    assert picker._speed_text.get() == "200%"
    for _ in range(60):
        picker._shift_speed(-1)
    assert picker._speed_text.get() == "25%"
    settings = picker._piano_settings
    settings.loudness.set("Velocity keys")
    settings.button_method.set("Arrow keys")
    assert settings._spots_button.instate(["disabled"])
    wait_for(root, lambda: picker._session_settings == (25, "Velocity keys", "Arrow keys"))
    assert picker._session is not None
    picker._session.seek(50.0)
    wait_for(root, lambda: picker._session is not None and picker._session.position_seconds == 50)
    picker._player._restart_button.invoke()
    wait_for(root, lambda: picker._session is not None and picker._session.position_seconds == 0)


def test_piano_makes_room_in_a_short_window(root: tk.Tk, picker: SongPicker) -> None:
    canvas = picker._player._piano_keys.canvas
    root.geometry("420x620")
    wait_for(root, lambda: root.winfo_height() == 620 and not canvas.winfo_manager())
    root.geometry("420x860")
    wait_for(root, lambda: bool(canvas.winfo_manager()))


@pytest.mark.parametrize("is_closed_with_f8", [True, False])
def test_timeline_click_right_after_a_speed_change_lands_where_it_was_clicked(
    root: tk.Tk,
    picker: SongPicker,
    is_closed_with_f8: bool,
) -> None:
    loader = picker._loader
    assert isinstance(loader, SongLoader)
    loader.can_finish.set()
    picker._song_list.select(0)
    wait_for(root, lambda: picker._session is not None)
    assert picker._session is not None
    if is_closed_with_f8:
        picker._session.close()
    timeline = picker._player._timeline
    for _ in range(10):
        picker._shift_speed(-1)
    timeline._bar.event_generate("<Button-1>", x=timeline._bar.winfo_width() // 2, y=5)
    wait_for(root, lambda: picker._session is not None and picker._session.position_seconds > 0)
    assert picker._session.position_seconds / timeline._duration == pytest.approx(0.5, abs=0.01)


def test_setting_spots_replaces_a_play_that_waits_for_the_sheet(
    root: tk.Tk,
    picker: SongPicker,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(button_setup, "WindowsDesktop", FakeDesktop)
    loader = picker._loader
    assert isinstance(loader, SongLoader)
    picker._song_list.select(0)
    picker._play()
    picker._toggle_button_setup()
    loader.can_finish.set()
    wait_for(root, lambda: picker._score is not None)
    picker._save_button_spots({})
    assert picker._current_transport() is Transport.STOPPED


def test_enter_in_the_search_box_keeps_a_found_song_or_picks_the_first(
    root: tk.Tk,
    picker: SongPicker,
) -> None:
    for name in ("A Song Again", "Other"):
        (picker._folder.path / f"{name}.pdf").touch()
    picker._refresh_songs()
    picker._song_list.select(0)

    def search(text: str) -> str:
        picker._search_text.set(text)
        picker._search.entry.focus_force()
        root.update()
        picker._search.entry.event_generate("<Return>")
        root.update()
        assert picker._selected_song is not None
        return picker._selected_song.stem

    assert search("a song") == "Composer - A Song"
    assert search("other") == "Other"
