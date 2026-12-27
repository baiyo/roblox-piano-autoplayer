#stellovate

from __future__ import annotations

import os
import sys
import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread
from tkinter import ttk

from roblox_piano.gui.button_setup import ButtonSetup
from roblox_piano.gui.piano_settings_panel import PianoSettingsPanel
from roblox_piano.gui.playback_session import PlaybackSession
from roblox_piano.gui.player_panel import (
    PlayerActions,
    PlayerPanel,
    Transport,
    build_shortcut_row,
)
from roblox_piano.gui.search_box import SearchBox
from roblox_piano.gui.song_list import SongList
from roblox_piano.gui.stepper import Stepper
from roblox_piano.gui.theme import Theme, load_theme
from roblox_piano.gui.widget_styles import QUIET_BUTTON, WidgetStyles
from roblox_piano.gui.windows_look import darken_title_bar, use_sharp_text
from roblox_piano.library.sheet_loader import SheetError, SheetLoader
from roblox_piano.library.song_folder import SongFolder
from roblox_piano.library.song_name import parse_song_name
from roblox_piano.playback.button_spots import (
    ButtonSpots,
    ButtonSpotsError,
    load_button_spots,
    save_button_spots,
)
from roblox_piano.playback.key_map import load_key_map
from roblox_piano.playback.piano_buttons import ButtonMethod
from roblox_piano.playback.piano_link import PianoSettings
from roblox_piano.playback.piano_panel import LoudnessMode, PianoState
from roblox_piano.playback.scheduler import (
    DEFAULT_HUMANISE_SECONDS,
    Schedule,
    ScheduleOptions,
    build_schedule,
)
from roblox_piano.score.model import Score

MESSAGE_POLL_MILLISECONDS = 50
FOLDER_POLL_MILLISECONDS = 2000
SETTINGS_DELAY_MILLISECONDS = 300
TASKBAR_AND_TITLE_HEIGHT = 100
NORMAL_DPI = 96
SPEED_STEP_PERCENT = 5
LOWEST_SPEED_PERCENT = 25
HIGHEST_SPEED_PERCENT = 200

SessionSettings = tuple[int, str, str]


class SongPicker:
    def __init__(
        self,
        root: tk.Tk,
        folder: SongFolder,
        theme: Theme,
        button_spots_path: Path,
        loader: SheetLoader,
    ) -> None:
        self._root = root
        self._folder = folder
        self._theme = theme
        self._styles = WidgetStyles(root, theme)
        self._key_map = load_key_map()
        self._loader = loader
        self._reading_progress: dict[Path, str] = {}
        self._songs: tuple[Path, ...] | None = None
        self._selected_song: Path | None = None
        self._score: Score | None = None
        self._plays_when_ready = False
        self._session: PlaybackSession | None = None
        self._session_settings: SessionSettings | None = None
        self._settings_timer: str | None = None
        self._piano = PianoState()
        self._button_spots_path = button_spots_path
        self._button_setup: ButtonSetup | None = None
        self._actions: SimpleQueue[Callable[[], None]] = SimpleQueue()
        self._search_text = tk.StringVar(root)
        self._speed_percent = 100
        self._speed_text = tk.StringVar(root, value="100%")
        self._transposition = tk.StringVar(root, value="0")
        self._build_window()
        self._player.show_song("Pick a song", "")
        self._player.show_status("Double-click a song to play it")
        self._search_text.trace_add("write", lambda *_: self._refresh_songs())
        self._watch_folder()
        self._run_actions()

    def _build_window(self) -> None:
        theme = self._theme
        self._root.title("Roblox Piano")
        taskbar_and_title = theme.px(TASKBAR_AND_TITLE_HEIGHT)
        available_height = self._root.winfo_screenheight() - taskbar_and_title
        width = theme.px(theme.window_width)
        height = min(theme.px(theme.window_height), available_height)
        self._root.geometry(f"{width}x{height}+0+0")
        self._root.minsize(width, min(theme.px(theme.minimum_height), height))
        self._root.configure(background=theme.background, padx=theme.px(16), pady=theme.px(16))
        self._root.attributes("-topmost", True)
        self._root.protocol("WM_DELETE_WINDOW", self._close)

        self._build_header()
        self._search = SearchBox(
            self._root,
            theme,
            self._search_text,
            lambda: self._song_list.take_focus(),
        )
        self._search.entry.pack(fill="x", pady=(theme.px(12), theme.px(8)))
        self._build_controls()
        self._song_list = SongList(self._root, theme, self._select_song, self._play)
        self._song_list.frame.pack(fill="both", expand=True)
        self._player.fit_window(height)
        self._root.bind("<Configure>", self._fit_window)

    def _fit_window(self, event: tk.Event[tk.Misc]) -> None:
        if event.widget is self._root:
            self._player.fit_window(event.height)

    def _build_header(self) -> None:
        theme = self._theme
        header = tk.Frame(self._root, background=theme.background)
        header.pack(fill="x")
        tk.Label(
            header,
            text="Songs",
            font=theme.strong_font,
            foreground=theme.text,
            background=theme.background,
            borderwidth=0,
            padx=0,
        ).pack(side="left")
        ttk.Button(
            header,
            text="Open folder",
            style=QUIET_BUTTON,
            command=self._open_folder,
        ).pack(side="right")

    def _build_controls(self) -> None:
        theme = self._theme
        build_shortcut_row(self._root, theme).pack(side="bottom", fill="x", pady=(theme.px(16), 0))
        self._piano_settings = PianoSettingsPanel(
            self._root,
            theme,
            self._toggle_button_setup,
            lambda: self._player.fold_warnings(),
        )
        self._piano_settings.frame.pack(side="bottom", fill="x", pady=(theme.px(8), 0))
        for value in (self._piano_settings.loudness, self._piano_settings.button_method):
            value.trace_add("write", lambda *_: self._apply_settings_soon())
        steppers = tk.Frame(self._root, background=theme.background)
        steppers.pack(side="bottom", fill="x", pady=(theme.px(16), 0))
        Stepper(
            steppers,
            theme,
            "Speed",
            self._speed_text,
            self._shift_speed,
        ).frame.pack(side="left")
        Stepper(
            steppers,
            theme,
            "Transpose",
            self._transposition,
            self._piano.shift_transposition,
        ).frame.pack(side="right")
        actions = PlayerActions(
            play=self._play,
            pause=self._pause,
            cancel=self._cancel_play,
            restart=self._restart,
            seek=self._seek,
            open_warnings=self._piano_settings.fold,
        )
        self._player = PlayerPanel(self._root, theme, actions)
        self._player.frame.pack(side="bottom", fill="x", pady=(theme.px(16), 0))
        hairline = tk.Frame(self._root, background=theme.hairline, height=theme.px(1))
        hairline.pack(side="bottom", fill="x", pady=(theme.px(8), 0))

    def _watch_folder(self) -> None:
        self._refresh_songs()
        self._root.after(FOLDER_POLL_MILLISECONDS, self._watch_folder)

    def _refresh_songs(self) -> None:
        search_text = self._search_text.get().strip()
        songs = self._folder.find_songs(search_text)
        if songs == self._songs and songs:
            return
        self._songs = songs
        empty_message = "Drop sheet music PDFs into the songs folder and they show up here."
        if search_text:
            empty_message = f"No songs match “{search_text}”"
        self._song_list.show(songs, empty_message)

    def _select_song(self, song: Path) -> None:
        self._cancel_button_setup()
        self._close_session()
        self._selected_song = song
        self._score = None
        self._plays_when_ready = False
        name = parse_song_name(song.stem)
        self._player.show_song(name.title, name.credit)
        self._player.show_schedule(None)
        self._player.enable_play()
        self._load_song(song)

    def _load_song(self, song: Path) -> None:
        if song in self._reading_progress:
            self._player.show_status(self._reading_progress[song])
            return
        self._show_progress(song, "Reading the sheet...")
        Thread(target=self._read_song, args=(song,), daemon=True).start()

    def _read_song(self, song: Path) -> None:
        try:
            score = self._loader.load(song, lambda text: self._show_progress_later(song, text))
        except SheetError as error:
            message = str(error)
            self._actions.put(lambda: self._show_load_error(song, message))
            return
        except Exception as error:
            message = f"This sheet could not be read: {error}"
            self._actions.put(lambda: self._show_load_error(song, message))
            return
        self._actions.put(lambda: self._use_score(song, score))

    def _show_progress_later(self, song: Path, message: str) -> None:
        self._actions.put(lambda: self._show_progress(song, message))

    def _show_progress(self, song: Path, message: str) -> None:
        self._reading_progress[song] = message
        if song == self._selected_song:
            self._player.show_status(message)

    def _show_load_error(self, song: Path, message: str) -> None:
        self._reading_progress.pop(song, None)
        if song == self._selected_song:
            self._plays_when_ready = False
            self._player.show_status(message, is_problem=True)

    def _use_score(self, song: Path, score: Score) -> None:
        self._reading_progress.pop(song, None)
        if song != self._selected_song:
            return
        self._score = score
        if self._button_setup is not None:
            return
        self._open_session()
        if self._plays_when_ready:
            self._plays_when_ready = False
            self._play()

    def _open_session(self) -> None:
        if self._score is None or self._selected_song is None:
            return
        self._close_session()
        schedule = build_schedule(
            self._score,
            self._key_map,
            ScheduleOptions(
                speed=self._speed_percent / 100,
                humanise_seconds=DEFAULT_HUMANISE_SECONDS,
            ),
        )
        if not schedule.events:
            self._player.show_status("There are no notes to play in this sheet.", is_problem=True)
            return
        self._show_loaded_song(self._selected_song, self._score, schedule)
        try:
            settings = PianoSettings(
                load_button_spots(self._button_spots_path),
                ButtonMethod(self._piano_settings.button_method.get()),
                LoudnessMode(self._piano_settings.loudness.get()),
            )
            session = PlaybackSession(
                schedule,
                self._piano,
                settings,
                self._show_status_later,
            )
        except (ButtonSpotsError, OSError) as error:
            self._player.show_status(str(error), is_problem=True)
            return
        self._session = session
        self._session_settings = self._current_settings()
        session.start()

    def _show_loaded_song(self, song: Path, score: Score, schedule: Schedule) -> None:
        name = parse_song_name(song.stem)
        details = [f"{len(score.notes):,} notes"]
        if name.credit:
            details.append(name.credit)
        warnings = list(score.warnings)
        if schedule.out_of_range_notes:
            warnings.append(f"{len(schedule.out_of_range_notes)} notes are outside the 88 keys.")
        self._player.show_song(name.title, " · ".join(details), warnings)
        self._player.show_schedule(schedule)

    def _show_status_later(self, message: str) -> None:
        self._actions.put(lambda: self._player.show_status(message))

    def _play(self) -> None:
        if self._selected_song is None:
            self._player.show_status("Pick a song first")
            return
        self._cancel_button_setup()
        if self._score is None:
            self._plays_when_ready = True
            self._load_song(self._selected_song)
            return
        self._ensure_session()
        if self._session is not None:
            self._session.play()

    def _pause(self) -> None:
        if self._session is not None:
            self._session.cancel_play()
        self._show_status_later("Paused. Press Play to carry on")

    def _cancel_play(self) -> None:
        self._plays_when_ready = False
        if self._session is not None:
            self._session.cancel_play()
            self._show_status_later("Press Play when you're ready")

    def _restart(self) -> None:
        if self._session is not None:
            self._session.stop()

    def _seek(self, share_of_song: float) -> None:
        self._ensure_session()
        if self._session is not None:
            self._session.seek_to_share(share_of_song)
            self._session.play()

    def _ensure_session(self) -> None:
        self._cancel_button_setup()
        if self._session is None or not self._session.is_running:
            self._open_session()
        else:
            self._apply_settings()

    def _shift_speed(self, direction: int) -> None:
        percent = self._speed_percent + direction * SPEED_STEP_PERCENT
        self._speed_percent = max(LOWEST_SPEED_PERCENT, min(HIGHEST_SPEED_PERCENT, percent))
        self._speed_text.set(f"{self._speed_percent}%")
        self._apply_settings_soon()

    def _apply_settings_soon(self) -> None:
        if self._settings_timer is not None:
            self._root.after_cancel(self._settings_timer)
        self._settings_timer = self._root.after(SETTINGS_DELAY_MILLISECONDS, self._apply_settings)

    def _apply_settings(self) -> None:
        """Open the song again with the new settings, at the same place in the music."""
        old_session, old_settings = self._session, self._session_settings
        if old_session is None or old_settings is None or not old_session.is_running:
            return
        if old_settings == self._current_settings():
            return
        is_waiting = old_session.is_waiting_to_play
        self._close_session()
        position = old_session.position_seconds * old_settings[0] / self._speed_percent
        self._open_session()
        if self._session is None:
            return
        self._session.seek(position)
        if is_waiting:
            self._session.play()

    def _current_settings(self) -> SessionSettings:
        return (
            self._speed_percent,
            self._piano_settings.loudness.get(),
            self._piano_settings.button_method.get(),
        )

    def _toggle_button_setup(self) -> None:
        if self._button_setup is not None:
            self._cancel_button_setup()
            self._player.show_status("Button spots left as they were")
            return
        self._plays_when_ready = False
        self._close_session()
        try:
            self._button_setup = ButtonSetup(
                self._root,
                self._player.show_status,
                self._save_button_spots,
            )
        except OSError as error:
            self._player.show_status(str(error), is_problem=True)
            return
        self._piano_settings.show_setting_spots(True)
        self._button_setup.start()

    def _cancel_button_setup(self) -> None:
        if self._button_setup is not None:
            self._button_setup.cancel()
            self._button_setup = None
            self._piano_settings.show_setting_spots(False)

    def _save_button_spots(self, spots: ButtonSpots) -> None:
        self._cancel_button_setup()
        try:
            save_button_spots(spots, self._button_spots_path)
        except OSError as error:
            message = f"The button spots could not be saved: {error}"
            self._player.show_status(message, is_problem=True)
            return
        self._player.show_status("Button spots saved. Press Play when you're ready.")

    def _open_folder(self) -> None:
        if sys.platform == "win32":
            os.startfile(self._folder.path)

    def _run_actions(self) -> None:
        try:
            self._run_queued_actions()
            self._transposition.set(_signed(self._piano.wanted_transposition))
            self._player.show_transport(self._current_transport())
            if self._session is not None:
                self._player.show_position(
                    self._session.position_seconds,
                    self._session.is_playing,
                )
        finally:
            self._root.after(MESSAGE_POLL_MILLISECONDS, self._run_actions)

    def _current_transport(self) -> Transport:
        if self._session is not None and self._session.is_running:
            if self._session.is_playing:
                return Transport.PLAYING
            if self._session.is_waiting_to_play:
                return Transport.WAITING
        return Transport.WAITING if self._plays_when_ready else Transport.STOPPED

    def _run_queued_actions(self) -> None:
        while True:
            try:
                action = self._actions.get_nowait()
            except Empty:
                return
            action()

    def _close_session(self) -> None:
        if self._session is not None:
            self._session.close()
            self._session = None

    def _close(self) -> None:
        self._close_session()
        self._root.destroy()
        self._loader.close()


def _signed(semitones: int) -> str:
    return f"{semitones:+d}" if semitones else "0"


def open_song_picker(songs_folder: Path, button_spots_path: Path, loader: SheetLoader) -> None:
    use_sharp_text()
    root = tk.Tk()
    theme = load_theme(root.winfo_fpixels("1i") / NORMAL_DPI)
    SongPicker(root, SongFolder(songs_folder), theme, button_spots_path, loader)
    darken_title_bar(root)
    root.mainloop()
