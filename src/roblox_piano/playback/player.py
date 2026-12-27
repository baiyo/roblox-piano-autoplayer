#stellovate

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Callable
from enum import Enum, auto

from roblox_piano.playback.interfaces import (
    Clock,
    KeySender,
    PlayerCommand,
    PlayerControls,
    PlayerRequest,
    SeekRequest,
)
from roblox_piano.playback.piano_panel import PianoPanel
from roblox_piano.playback.scheduler import KeyAction, KeyEvent, Schedule

POLL_SECONDS = 0.005


class PlayerState(Enum):
    READY = auto()
    PLAYING = auto()
    PAUSED = auto()


class Player:
    def __init__(
        self,
        schedule: Schedule,
        sender: KeySender,
        panel: PianoPanel,
        controls: PlayerControls,
        clock: Clock,
        report: Callable[[str], None],
    ) -> None:
        self._events = schedule.events
        self._duration = schedule.duration_seconds
        self._sender = sender
        self._panel = panel
        self._controls = controls
        self._clock = clock
        self._report = report
        self._state = PlayerState.READY
        self._next_event = 0
        self._position = 0.0
        self._origin = 0.0
        self._has_reported_block = False

    @property
    def position_seconds(self) -> float:
        if self._state is PlayerState.PLAYING:
            return min(self._clock.now() - self._origin, self._duration)
        return self._position

    @property
    def is_playing(self) -> bool:
        return self._state is PlayerState.PLAYING

    def run(self) -> None:
        self._report("Ready. Click the Roblox piano, then press F6 to play or pause.")
        try:
            while self._handle_command(self._controls.poll_command()):
                if self._state is PlayerState.PLAYING:
                    self._advance()
                self._report_blocked_buttons()
                self._clock.sleep(self._seconds_until_next_step())
        finally:
            self._position = self.position_seconds
            self._state = PlayerState.PAUSED
            self._sender.release_all()

    def _handle_command(self, command: PlayerRequest | None) -> bool:
        if isinstance(command, SeekRequest):
            self._seek(command.seconds)
        if command is PlayerCommand.QUIT:
            return False
        if command is PlayerCommand.STOP:
            self._rewind("Back at the start. Press F6 to play.")
        if command is PlayerCommand.TOGGLE_PAUSE:
            if self._state is PlayerState.PLAYING:
                self._pause("Paused. Press F6 to carry on.")
            else:
                self._start()
        if command is PlayerCommand.TRANSPOSE_UP:
            self._shift_transposition(1)
        if command is PlayerCommand.TRANSPOSE_DOWN:
            self._shift_transposition(-1)
        return True

    def _shift_transposition(self, semitones: int) -> None:
        if not self._controls.is_target_focused():
            return
        self._report(f"Transpose: {self._panel.shift_transposition(semitones):+d}")

    def _report_blocked_buttons(self) -> None:
        if self._panel.is_blocked and not self._has_reported_block:
            self._report(
                "The piano's buttons could not be clicked. Move other windows off the piano."
            )
        self._has_reported_block = self._panel.is_blocked

    def _seek(self, seconds: float) -> None:
        self._sender.release_all()
        self._position = max(0.0, min(seconds, self._duration))
        self._next_event = bisect_left(
            self._events,
            self._position,
            hi=len(self._events) - 1,
            key=lambda event: event.time_seconds,
        )
        self._origin = self._clock.now() - self._position

    def _start(self) -> None:
        if not self._controls.is_target_focused():
            self._report("Roblox is not the active window. Click it, then press F6.")
            return
        self._panel.apply_transposition()
        self._panel.reset_volume()
        self._prepare_next_loudness(float("inf"))
        self._origin = self._clock.now() - self._position
        self._state = PlayerState.PLAYING
        self._report("Playing")

    def _pause(self, message: str) -> None:
        self._position = self._clock.now() - self._origin
        self._state = PlayerState.PAUSED
        self._sender.release_all()
        self._report(message)

    def _rewind(self, message: str) -> None:
        self._sender.release_all()
        self._state = PlayerState.READY
        self._next_event = 0
        self._position = 0.0
        self._report(message)

    def _advance(self) -> None:
        if not self._controls.is_target_focused():
            self._pause("Paused because Roblox lost focus. Click it, then press F6.")
            return
        self._panel.apply_transposition()
        elapsed = self._clock.now() - self._origin
        while self._next_event < len(self._events):
            if self._events[self._next_event].time_seconds > elapsed:
                return
            self._send(self._take_simultaneous_events())
            self._prepare_next_loudness(self._seconds_until_next_event())
        self._rewind("Finished. Press F6 to play again or F8 to quit.")

    def _take_simultaneous_events(self) -> list[KeyEvent]:
        first_index = self._next_event
        time_seconds = self._events[first_index].time_seconds
        while (
            self._next_event < len(self._events)
            and self._events[self._next_event].time_seconds == time_seconds
        ):
            self._next_event += 1
        return list(self._events[first_index:self._next_event])

    def _send(self, events: list[KeyEvent]) -> None:
        releases = [event.stroke for event in events if event.action is KeyAction.RELEASE]
        presses = [event.stroke for event in events if event.action is KeyAction.PRESS]
        if releases:
            self._sender.release(releases)
        if presses:
            self._panel.strike_with(_loudest_press(events))
            self._sender.press(presses)

    def _prepare_next_loudness(self, available_seconds: float) -> None:
        for index in range(self._next_event, len(self._events)):
            event = self._events[index]
            if event.action is KeyAction.PRESS:
                self._panel.prepare_loudness(self._chord_loudness(index), available_seconds)
                return

    def _chord_loudness(self, first_press: int) -> int:
        time_seconds = self._events[first_press].time_seconds
        chord: list[KeyEvent] = []
        for index in range(first_press, len(self._events)):
            if self._events[index].time_seconds != time_seconds:
                break
            chord.append(self._events[index])
        return _loudest_press(chord)

    def _seconds_until_next_event(self) -> float:
        if self._next_event == len(self._events):
            return 0.0
        return self._origin + self._events[self._next_event].time_seconds - self._clock.now()

    def _seconds_until_next_step(self) -> float:
        if self._state is not PlayerState.PLAYING:
            return POLL_SECONDS
        return min(POLL_SECONDS, max(0.0, self._seconds_until_next_event()))


def _loudest_press(events: list[KeyEvent]) -> int:
    return max(event.loudness for event in events if event.action is KeyAction.PRESS)
