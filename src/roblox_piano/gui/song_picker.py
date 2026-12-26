#stellovate

from __future__ import annotations

import os
import sys
import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread

from roblox_piano.gui.button_setup import ButtonSetup
from roblox_piano.gui.playback_session import PlaybackSession
from roblox_piano.gui.theme import Theme, load_theme
from roblox_piano.gui.timeline import Timeline, format_time
from roblox_piano.library.sheet_loader import SheetError, SheetLoader
from roblox_piano.library.song_folder import SongFolder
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
    ScheduleOptions,
    build_schedule,
)
from roblox_piano.score.model import Score

MESSAGE_POLL_MILLISECONDS = 50
FOLDER_POLL_MILLISECONDS = 2000
WRAP_WIDTH = 380
TASKBAR_AND_TITLE_HEIGHT = 100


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
        self._key_map = load_key_map()
        self._loader = loader
        self._reading_progress: dict[Path, str] = {}
        self._songs: tuple[Path, ...] = ()
        self._selected_song: Path | None = None
        self._score: Score | None = None
        self._session: PlaybackSession | None = None
        self._session_settings: tuple[float, str, str] | None = None
        self._piano = PianoState()
        self._button_spots_path = button_spots_path
        self._button_setup: ButtonSetup | None = None
        self._actions: SimpleQueue[Callable[[], None]] = SimpleQueue()
        self._search_text = tk.StringVar(root)
        self._speed = tk.DoubleVar(root, value=1.0)
        self._loudness = tk.StringVar(root, value=LoudnessMode.VOLUME.value)
        self._button_method = tk.StringVar(root, value=ButtonMethod.MOUSE.value)
        self._transposition = tk.StringVar(root, value="0")
        self._song_info = tk.StringVar(root, value="Pick a song to load it.")
        self._status = tk.StringVar(root)
        self._build_window()
        self._search_text.trace_add("write", lambda *_: self._refresh_songs())
        self._watch_folder()
        self._run_actions()

    def _build_window(self) -> None:
        theme = self._theme
        self._root.title("Roblox Piano")
        available_height = self._root.winfo_screenheight() - TASKBAR_AND_TITLE_HEIGHT
        height = min(theme.window_height, available_height)
        self._root.geometry(f"{theme.window_width}x{height}+0+0")
        self._root.configure(background=theme.background, padx=16, pady=16)
        self._root.attributes("-topmost", True)
        self._root.protocol("WM_DELETE_WINDOW", self._close)

        self._label("Songs", theme.title_font, theme.text).pack(anchor="w")
        search = tk.Entry(
            self._root,
            textvariable=self._search_text,
            font=theme.body_font,
            background=theme.surface,
            foreground=theme.text,
            insertbackground=theme.text,
            relief="flat",
        )
        search.pack(fill="x", pady=(8, 8), ipady=6)
        self._build_controls()
        self._build_song_list()

    def _build_controls(self) -> None:
        theme = self._theme
        controls = tk.Frame(self._root, background=theme.background)
        controls.pack(side="bottom", fill="x")
        for text, color in ((self._song_info, theme.text), (self._status, theme.muted_text)):
            tk.Label(
                controls,
                textvariable=text,
                font=theme.small_font,
                foreground=color,
                background=theme.background,
                wraplength=WRAP_WIDTH,
                justify="left",
            ).pack(anchor="w", pady=(8, 0))
        self._timeline = Timeline(controls, theme, self._seek)
        self._timeline.frame.pack(fill="x", pady=(8, 0))
        tk.Scale(
            controls,
            variable=self._speed,
            from_=0.25,
            to=2.0,
            resolution=0.05,
            orient="horizontal",
            label="Speed",
            font=theme.small_font,
            foreground=theme.text,
            background=theme.background,
            troughcolor=theme.surface,
            highlightthickness=0,
            borderwidth=0,
        ).pack(fill="x", pady=(8, 0))
        self._build_piano_settings(controls)
        buttons = tk.Frame(controls, background=theme.background)
        buttons.pack(fill="x")
        self._button(buttons, "Play", self._play, is_primary=True)
        self._button(buttons, "Stop", self._stop)
        self._button(buttons, "Open songs folder", self._open_folder)

    def _build_piano_settings(self, parent: tk.Frame) -> None:
        theme = self._theme
        transpose_row = self._setting_row(parent, "Transpose")
        self._button(transpose_row, "-", lambda: self._shift_transposition(-1))
        tk.Label(
            transpose_row,
            textvariable=self._transposition,
            width=3,
            font=theme.body_font,
            foreground=theme.accent,
            background=theme.background,
        ).pack(side="left", padx=(0, 8))
        self._button(transpose_row, "+", lambda: self._shift_transposition(1))
        loudness_row = self._setting_row(parent, "Loudness")
        self._menu(loudness_row, self._loudness, [mode.value for mode in LoudnessMode])
        method_row = self._setting_row(parent, "Press piano buttons with")
        self._menu(method_row, self._button_method, [method.value for method in ButtonMethod])
        self._button(method_row, "Set spots", self._set_button_spots)
        method_row.pack_configure(pady=(8, 12))

    def _setting_row(self, parent: tk.Frame, text: str) -> tk.Frame:
        row = tk.Frame(parent, background=self._theme.background)
        row.pack(fill="x", pady=(8, 0))
        tk.Label(
            row,
            text=text,
            font=self._theme.small_font,
            foreground=self._theme.text,
            background=self._theme.background,
        ).pack(side="left", padx=(0, 8))
        return row

    def _menu(self, parent: tk.Frame, variable: tk.StringVar, choices: list[str]) -> None:
        theme = self._theme
        menu = tk.OptionMenu(parent, variable, *choices)
        menu.configure(
            font=theme.small_font,
            background=theme.surface,
            foreground=theme.text,
            activebackground=theme.selected,
            activeforeground=theme.text,
            highlightthickness=0,
            relief="flat",
        )
        menu.pack(side="left", padx=(0, 8))

    def _build_song_list(self) -> None:
        theme = self._theme
        frame = tk.Frame(self._root, background=theme.surface)
        frame.pack(fill="both", expand=True)
        scrollbar = tk.Scrollbar(frame)
        scrollbar.pack(side="right", fill="y")
        self._song_list = tk.Listbox(
            frame,
            font=theme.body_font,
            background=theme.surface,
            foreground=theme.text,
            selectbackground=theme.selected,
            selectforeground=theme.accent,
            activestyle="none",
            highlightthickness=0,
            borderwidth=8,
            relief="flat",
            exportselection=False,
            yscrollcommand=scrollbar.set,
        )
        self._song_list.pack(side="left", fill="both", expand=True)
        scrollbar.configure(command=self._song_list.yview)
        self._song_list.bind("<<ListboxSelect>>", lambda _: self._load_selected_song())

    def _label(self, text: str, font: tuple[str, int], color: str) -> tk.Label:
        return tk.Label(
            self._root,
            text=text,
            font=font,
            foreground=color,
            background=self._theme.background,
        )

    def _button(
        self,
        parent: tk.Frame,
        text: str,
        command: Callable[[], None],
        is_primary: bool = False,
    ) -> None:
        theme = self._theme
        tk.Button(
            parent,
            text=text,
            command=command,
            font=theme.body_font,
            background=theme.accent if is_primary else theme.surface,
            foreground=theme.accent_text if is_primary else theme.text,
            activebackground=theme.selected,
            activeforeground=theme.text,
            relief="flat",
            padx=14,
            pady=6,
        ).pack(side="left", padx=(0, 8))

    def _watch_folder(self) -> None:
        self._refresh_songs()
        self._root.after(FOLDER_POLL_MILLISECONDS, self._watch_folder)

    def _refresh_songs(self) -> None:
        songs = self._folder.find_songs(self._search_text.get())
        if not songs and not self._search_text.get():
            self._status.set("Drop sheet music PDFs into the songs folder and they show up here.")
        if songs == self._songs:
            return
        self._songs = songs
        self._song_list.delete(0, "end")
        for index, song in enumerate(songs):
            self._song_list.insert("end", song.stem)
            if song == self._selected_song:
                self._song_list.selection_set(index)

    def _load_selected_song(self) -> None:
        selection = self._song_list.curselection()  # type: ignore[no-untyped-call]
        if not selection:
            return
        song = self._songs[selection[0]]
        self._cancel_button_setup()
        self._close_session()
        self._selected_song = song
        self._score = None
        self._song_info.set(song.stem)
        if song in self._reading_progress:
            self._status.set(self._reading_progress[song])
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
            self._status.set(message)

    def _show_load_error(self, song: Path, message: str) -> None:
        self._reading_progress.pop(song, None)
        if song == self._selected_song:
            self._status.set(message)

    def _use_score(self, song: Path, score: Score) -> None:
        self._reading_progress.pop(song, None)
        if song != self._selected_song:
            return
        self._score = score
        if self._button_setup is None:
            self._open_session()

    def _open_session(self) -> None:
        if self._score is None or self._selected_song is None:
            return
        self._close_session()
        speed = self._speed.get()
        schedule = build_schedule(
            self._score,
            self._key_map,
            ScheduleOptions(speed=speed, humanise_seconds=DEFAULT_HUMANISE_SECONDS),
        )
        if not schedule.events:
            self._status.set("There are no notes to play in this sheet.")
            return
        self._timeline.set_duration(schedule.duration_seconds)
        details = [
            f"{self._selected_song.stem}: {len(self._score.notes)} notes, "
            f"{format_time(schedule.duration_seconds)}",
            *self._score.warnings[:2],
        ]
        if schedule.out_of_range_notes:
            details.append(f"{len(schedule.out_of_range_notes)} notes are outside the 88 keys.")
        self._song_info.set("\n".join(details))
        try:
            settings = PianoSettings(
                load_button_spots(self._button_spots_path),
                ButtonMethod(self._button_method.get()),
                LoudnessMode(self._loudness.get()),
            )
            session = PlaybackSession(
                schedule,
                self._piano,
                settings,
                self._show_status_later,
            )
        except (ButtonSpotsError, OSError) as error:
            self._status.set(str(error))
            return
        self._session = session
        self._session_settings = self._current_settings()
        session.start()

    def _show_status_later(self, message: str) -> None:
        self._actions.put(lambda: self._status.set(message))

    def _play(self) -> None:
        if self._score is None:
            if self._selected_song is None:
                self._status.set("Pick a song first.")
            return
        self._ensure_session()
        if self._session is not None:
            self._session.play()

    def _ensure_session(self) -> None:
        self._cancel_button_setup()
        is_open = self._session is not None and self._session.is_running
        if not is_open or self._session_settings != self._current_settings():
            self._open_session()

    def _current_settings(self) -> tuple[float, str, str]:
        return self._speed.get(), self._loudness.get(), self._button_method.get()

    def _seek(self, seconds: float) -> None:
        old_speed = self._session_settings[0] if self._session_settings else self._speed.get()
        self._ensure_session()
        if self._session is not None:
            self._session.seek(seconds * old_speed / self._speed.get())

    def _shift_transposition(self, semitones: int) -> None:
        self._piano.shift_transposition(semitones)

    def _set_button_spots(self) -> None:
        self._cancel_button_setup()
        self._close_session()
        try:
            self._button_setup = ButtonSetup(self._root, self._status.set, self._save_button_spots)
        except OSError as error:
            self._status.set(str(error))
            return
        self._button_setup.start()

    def _cancel_button_setup(self) -> None:
        if self._button_setup is not None:
            self._button_setup.cancel()
            self._button_setup = None

    def _save_button_spots(self, spots: ButtonSpots) -> None:
        self._button_setup = None
        try:
            save_button_spots(spots, self._button_spots_path)
        except OSError as error:
            self._status.set(f"The button spots could not be saved: {error}")
            return
        self._status.set("Button spots saved. Press Play when you're ready.")

    def _stop(self) -> None:
        if self._session is not None:
            self._session.stop()

    def _open_folder(self) -> None:
        if sys.platform == "win32":
            os.startfile(self._folder.path)

    def _run_actions(self) -> None:
        try:
            self._run_queued_actions()
            self._transposition.set(f"{self._piano.wanted_transposition:+d}")
            if self._session is not None:
                self._timeline.show_position(self._session.position_seconds)
        finally:
            self._root.after(MESSAGE_POLL_MILLISECONDS, self._run_actions)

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


def open_song_picker(songs_folder: Path, button_spots_path: Path, loader: SheetLoader) -> None:
    root = tk.Tk()
    SongPicker(root, SongFolder(songs_folder), load_theme(), button_spots_path, loader)
    root.mainloop()
