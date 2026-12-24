#stellovate

from __future__ import annotations

from collections.abc import Callable
from enum import Enum, auto

from roblox_piano.playback.interfaces import Clock, KeySender, PlayerCommand, PlayerControls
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
        controls: PlayerControls,
        clock: Clock,
        report: Callable[[str], None],
    ) -> None:
        self._events = schedule.events
        self._sender = sender
        self._controls = controls
        self._clock = clock
        self._report = report
        self._state = PlayerState.READY
        self._next_event = 0
        self._position = 0.0
        self._origin = 0.0

    def run(self) -> None:
        self._report("Ready. Click the Roblox piano, then press F6 to play.")
        self._report("F6 = play/pause, F7 = back to the start, F8 = quit")
        try:
            while self._handle_command(self._controls.poll_command()):
                if self._state is PlayerState.PLAYING:
                    self._advance()
                self._clock.sleep(self._seconds_until_next_step())
        finally:
            self._sender.release_all()

    def _handle_command(self, command: PlayerCommand | None) -> bool:
        if command is PlayerCommand.QUIT:
            return False
        if command is PlayerCommand.STOP:
            self._rewind("Back at the start. Press F6 to play.")
        if command is PlayerCommand.TOGGLE_PAUSE:
            if self._state is PlayerState.PLAYING:
                self._pause("Paused. Press F6 to carry on.")
            else:
                self._start()
        return True

    def _start(self) -> None:
        if not self._controls.is_target_focused():
            self._report("Roblox is not the active window. Click it, then press F6.")
            return
        self._origin = self._clock.now() - self._position
        self._state = PlayerState.PLAYING
        self._report("Playing.")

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
        elapsed = self._clock.now() - self._origin
        while self._next_event < len(self._events):
            if self._events[self._next_event].time_seconds > elapsed:
                return
            self._send(self._take_simultaneous_events())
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
            self._sender.press(presses)

    def _seconds_until_next_step(self) -> float:
        if self._state is not PlayerState.PLAYING:
            return POLL_SECONDS
        next_time = self._origin + self._events[self._next_event].time_seconds
        return min(POLL_SECONDS, max(0.0, next_time - self._clock.now()))
