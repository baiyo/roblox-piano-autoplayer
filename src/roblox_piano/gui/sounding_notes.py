#stellovate

from __future__ import annotations

from bisect import bisect_right

from roblox_piano.playback.scheduler import KeyAction, Schedule

RECENT_SECONDS = 0.1


class SoundingNotes:
    """Follow a song and tell which keys are down, including ones pressed only briefly."""

    def __init__(self, schedule: Schedule) -> None:
        self._events = schedule.events
        self._held: set[int] = set()
        self._next_event = 0
        self._position = 0.0

    def move_to(self, seconds: float) -> frozenset[int]:
        if seconds < self._position:
            self._held.clear()
            self._next_event = 0
        self._position = seconds
        end = bisect_right(self._events, seconds, key=lambda event: event.time_seconds)
        just_pressed: set[int] = set()
        for event in self._events[self._next_event : end]:
            if event.action is KeyAction.RELEASE:
                self._held.discard(event.midi_pitch)
                continue
            self._held.add(event.midi_pitch)
            if event.time_seconds >= seconds - RECENT_SECONDS:
                just_pressed.add(event.midi_pitch)
        self._next_event = end
        return frozenset(self._held | just_pressed)
