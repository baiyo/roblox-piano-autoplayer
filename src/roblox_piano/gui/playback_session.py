#stellovate

from __future__ import annotations

from collections.abc import Callable
from queue import Empty, SimpleQueue
from threading import Event, Thread

from roblox_piano.playback.interfaces import (
    Clock,
    PlayerCommand,
    PlayerControls,
    PlayerRequest,
    SeekRequest,
)
from roblox_piano.playback.piano_link import PianoSettings, build_player
from roblox_piano.playback.piano_panel import PianoState
from roblox_piano.playback.scheduler import Schedule
from roblox_piano.playback.system_clock import SystemClock
from roblox_piano.playback.windows_desktop import WindowsDesktop

FOCUS_DELAY_SECONDS = 1.0


class SessionControls:
    def __init__(self, desktop: PlayerControls, clock: Clock) -> None:
        self._desktop = desktop
        self._clock = clock
        self._play_requested = Event()
        self._stop_requested = Event()
        self._close_requested = Event()
        self._seek_requests: SimpleQueue[SeekRequest] = SimpleQueue()
        self._focused_since: float | None = None

    def request_seek(self, seconds: float) -> None:
        self._seek_requests.put(SeekRequest(seconds))

    def request_play(self) -> None:
        self._play_requested.set()

    def cancel_play(self) -> None:
        self._play_requested.clear()

    def is_waiting_to_play(self) -> bool:
        return self._play_requested.is_set()

    def request_stop(self) -> None:
        self._play_requested.clear()
        self._stop_requested.set()

    def request_close(self) -> None:
        self._close_requested.set()

    def is_closing(self) -> bool:
        return self._close_requested.is_set()

    def is_target_focused(self) -> bool:
        return self._desktop.is_target_focused()

    def poll_command(self) -> PlayerRequest | None:
        if self._close_requested.is_set():
            return PlayerCommand.QUIT
        if self._stop_requested.is_set():
            self._stop_requested.clear()
            return PlayerCommand.STOP
        try:
            return self._seek_requests.get_nowait()
        except Empty:
            pass
        hotkey = self._desktop.poll_command()
        if hotkey is not None:
            if hotkey in (PlayerCommand.TOGGLE_PAUSE, PlayerCommand.STOP):
                self._play_requested.clear()
            return hotkey
        if self._is_ready_to_play():
            self._play_requested.clear()
            return PlayerCommand.TOGGLE_PAUSE
        return None

    def _is_ready_to_play(self) -> bool:
        if not self._play_requested.is_set() or not self.is_target_focused():
            self._focused_since = None
            return False
        now = self._clock.now()
        if self._focused_since is None:
            self._focused_since = now
        return now - self._focused_since >= FOCUS_DELAY_SECONDS


class PlaybackSession:
    def __init__(
        self,
        schedule: Schedule,
        piano: PianoState,
        settings: PianoSettings,
        report: Callable[[str], None],
    ) -> None:
        self._report = report
        self._duration = schedule.duration_seconds
        clock = SystemClock()
        self._desktop = WindowsDesktop(allow_any_window=False)
        self._controls = SessionControls(self._desktop, clock)
        self._player = build_player(
            schedule,
            self._desktop,
            self._controls,
            clock,
            piano,
            settings,
            report,
        )
        self._thread = Thread(target=self._run, daemon=True)

    @property
    def is_running(self) -> bool:
        return self._thread.is_alive()

    @property
    def is_playing(self) -> bool:
        return self._player.is_playing

    @property
    def is_waiting_to_play(self) -> bool:
        return self._controls.is_waiting_to_play()

    @property
    def position_seconds(self) -> float:
        return self._player.position_seconds

    def start(self) -> None:
        self._thread.start()

    def play(self) -> None:
        self._controls.request_play()
        self._report("Now click your Roblox piano. The song starts one second later.")

    def seek_to_share(self, share: float) -> None:
        self.seek(share * self._duration)

    def seek(self, seconds: float) -> None:
        self._controls.request_seek(seconds)

    def cancel_play(self) -> None:
        self._controls.cancel_play()

    def stop(self) -> None:
        self._controls.request_stop()

    def close(self) -> None:
        self._controls.request_close()
        self._thread.join()

    def _run(self) -> None:
        try:
            with self._desktop:
                self._player.run()
            if not self._controls.is_closing():
                self._report("Song closed. Press Play to open it again.")
        except OSError as error:
            self._report(str(error))
