#stellovate

from __future__ import annotations

import ctypes
import sys
from collections.abc import Sequence

import pytest

from roblox_piano.playback.interfaces import PianoButton, PlayerCommand, PlayerRequest, SeekRequest
from roblox_piano.playback.key_map import KeyStroke, load_key_map
from roblox_piano.playback.piano_panel import LoudnessMode, PianoPanel, PianoState
from roblox_piano.playback.player import Player
from roblox_piano.playback.scan_code_sender import ScanCodeInput, ScanCodeSender
from roblox_piano.playback.scheduler import build_schedule
from roblox_piano.playback.windows_desktop import NativeInput, WindowsDesktop, build_native_input
from roblox_piano.score.model import Note, Score, TempoChange

KEY_MAP = load_key_map()
SHIFT = 0x2A
T_KEY = 0x14


class FakeClock:
    def __init__(self) -> None:
        self.time = 0.0

    def now(self) -> float:
        return self.time

    def sleep(self, seconds: float) -> None:
        self.time += max(seconds, 0.0001)


class ScriptedControls:
    def __init__(
        self,
        clock: FakeClock,
        commands: list[tuple[float, PlayerRequest]],
        unfocused: tuple[float, float] = (0.0, 0.0),
    ) -> None:
        self._clock = clock
        self._commands = commands
        self._unfocused = unfocused

    def poll_command(self) -> PlayerRequest | None:
        if self._commands and self._clock.time >= self._commands[0][0]:
            return self._commands.pop(0)[1]
        return None

    def is_target_focused(self) -> bool:
        return not self._unfocused[0] <= self._clock.time < self._unfocused[1]


class RecordingSender:
    def __init__(self, clock: FakeClock) -> None:
        self._clock = clock
        self.presses: list[tuple[float, list[str]]] = []
        self.held: set[str] = set()
        self.velocities: list[int] = []

    def press(self, strokes: Sequence[KeyStroke]) -> None:
        self.presses.append((round(self._clock.time, 2), [stroke.label for stroke in strokes]))
        self.held.update(stroke.physical_key for stroke in strokes)

    def release(self, strokes: Sequence[KeyStroke]) -> None:
        self.held.difference_update(stroke.physical_key for stroke in strokes)

    def release_all(self) -> None:
        self.held.clear()

    def set_velocity(self, loudness: int) -> None:
        self.velocities.append(loudness)


class RecordingButtons:
    def __init__(self, is_blocked: bool = False) -> None:
        self.pressed: list[PianoButton] = []
        self._is_blocked = is_blocked

    def press(self, button: PianoButton) -> bool:
        if self._is_blocked:
            return False
        self.pressed.append(button)
        return True

    @property
    def transpose_presses(self) -> list[PianoButton]:
        transpose_buttons = (PianoButton.TRANSPOSE_UP, PianoButton.TRANSPOSE_DOWN)
        return [button for button in self.pressed if button in transpose_buttons]


class PianoVolume:
    def __init__(self, percent: int, missed_presses: frozenset[int] = frozenset()) -> None:
        self.percent = percent
        self._missed_presses = missed_presses
        self._press_count = 0

    def press(self, button: PianoButton) -> bool:
        self._press_count += 1
        if self._press_count not in self._missed_presses:
            step = 20 if button is PianoButton.VOLUME_UP else -20
            self.percent = max(0, min(100, self.percent + step))
        return True


def run_player(
    commands: list[tuple[float, PlayerRequest]],
    unfocused: tuple[float, float] = (0.0, 0.0),
    buttons: RecordingButtons | None = None,
) -> tuple[RecordingSender, list[str]]:
    buttons = buttons or RecordingButtons()
    score = Score("Test", (Note(0, 60, 1), Note(0, 64, 1), Note(1, 62, 1)), (TempoChange(0, 60),))
    clock = FakeClock()
    sender = RecordingSender(clock)
    messages: list[str] = []
    controls = ScriptedControls(clock, commands, unfocused)
    panel = PianoPanel(sender, buttons, PianoState(), LoudnessMode.VOLUME)
    Player(build_schedule(score, KEY_MAP), sender, panel, controls, clock, messages.append).run()
    return sender, messages


def test_waits_for_play_then_keeps_time() -> None:
    sender, _ = run_player([(1, PlayerCommand.TOGGLE_PAUSE), (5, PlayerCommand.QUIT)])
    assert sender.presses == [(1.0, ["t", "u"]), (2.0, ["y"])]
    assert not sender.held


def test_pause_keeps_the_position() -> None:
    sender, _ = run_player(
        [
            (0, PlayerCommand.TOGGLE_PAUSE),
            (0.5, PlayerCommand.TOGGLE_PAUSE),
            (3, PlayerCommand.TOGGLE_PAUSE),
            (6, PlayerCommand.QUIT),
        ]
    )
    assert [time for time, _ in sender.presses] == pytest.approx([0, 3.5], abs=0.02)


def test_stop_goes_back_to_the_start() -> None:
    sender, _ = run_player(
        [
            (0, PlayerCommand.TOGGLE_PAUSE),
            (0.5, PlayerCommand.STOP),
            (1, PlayerCommand.TOGGLE_PAUSE),
            (1.5, PlayerCommand.QUIT),
        ]
    )
    assert [labels for _, labels in sender.presses] == [["t", "u"], ["t", "u"]]
    assert not sender.held


def test_losing_focus_pauses_and_sends_nothing() -> None:
    sender, messages = run_player(
        [(0, PlayerCommand.TOGGLE_PAUSE), (4, PlayerCommand.QUIT)],
        unfocused=(0.5, 9),
    )
    assert len(sender.presses) == 1
    assert any("lost focus" in message for message in messages)


def test_play_is_refused_when_roblox_is_not_focused() -> None:
    sender, messages = run_player(
        [(0, PlayerCommand.TOGGLE_PAUSE), (4, PlayerCommand.QUIT)],
        unfocused=(0, 9),
    )
    assert not sender.presses
    assert any("not the active window" in message for message in messages)


def test_modifier_wraps_only_its_own_keys() -> None:
    sent: list[ScanCodeInput] = []
    sender = ScanCodeSender(sent.extend, lambda _: None, 0.01)
    sender.press([KEY_MAP[61], KEY_MAP[64]])
    assert sent == [
        ScanCodeInput(0x16, True),
        ScanCodeInput(SHIFT, True),
        ScanCodeInput(T_KEY, True),
        ScanCodeInput(SHIFT, False),
    ]
    sent.clear()
    sender.release_all()
    assert sent == [ScanCodeInput(T_KEY, False), ScanCodeInput(0x16, False)]
    sent.clear()
    sender.release([KEY_MAP[61]])
    assert not sent


def test_modifier_is_released_when_interrupted() -> None:
    sent: list[ScanCodeInput] = []

    def interrupt(_: float) -> None:
        raise KeyboardInterrupt

    sender = ScanCodeSender(sent.extend, interrupt, 0.01)
    with pytest.raises(KeyboardInterrupt):
        sender.press([KEY_MAP[61]])
    assert sent == [ScanCodeInput(SHIFT, True), ScanCodeInput(SHIFT, False)]


def test_native_input_layout() -> None:
    if ctypes.sizeof(ctypes.c_void_p) == 8:
        assert ctypes.sizeof(NativeInput) == 40
    native = build_native_input(ScanCodeInput(T_KEY, False))
    keyboard = native.payload.keyboard
    assert (native.kind, keyboard.scan_code, keyboard.flags) == (1, T_KEY, 0x000A)


@pytest.mark.skipif(sys.platform == "win32", reason="covers the message on other systems")
def test_other_systems_get_a_clear_message() -> None:
    with pytest.raises(OSError, match="needs Windows"):
        WindowsDesktop(allow_any_window=False)


def test_seek_jumps_and_keeps_playing() -> None:
    sender, _ = run_player(
        [
            (1, PlayerCommand.TOGGLE_PAUSE),
            (1.1, SeekRequest(0.9)),
            (5, PlayerCommand.QUIT),
        ]
    )
    assert [labels for _, labels in sender.presses] == [["t", "u"], ["y"]]
    assert sender.presses[1][0] == pytest.approx(1.2, abs=0.011)


def test_transpose_presses_the_piano_buttons_while_playing() -> None:
    buttons = RecordingButtons()
    _, messages = run_player(
        [
            (1, PlayerCommand.TOGGLE_PAUSE),
            (1.2, PlayerCommand.TRANSPOSE_UP),
            (1.4, PlayerCommand.TRANSPOSE_DOWN),
            (1.5, PlayerCommand.TRANSPOSE_DOWN),
            (5, PlayerCommand.QUIT),
        ],
        buttons=buttons,
    )
    assert buttons.transpose_presses == [
        PianoButton.TRANSPOSE_UP,
        PianoButton.TRANSPOSE_DOWN,
        PianoButton.TRANSPOSE_DOWN,
    ]
    assert "Transpose: -1" in messages


def test_volume_catches_up_only_as_fast_as_there_is_time() -> None:
    buttons = RecordingButtons()
    state = PianoState()
    panel = PianoPanel(RecordingSender(FakeClock()), buttons, state, LoudnessMode.VOLUME)
    panel.prepare_loudness(49, 0.07)
    assert buttons.pressed == [PianoButton.VOLUME_DOWN] * 2
    assert state.volume_percent == 60
    panel.prepare_loudness(49, 1.0)
    assert state.volume_percent == 40
    panel.prepare_loudness(112, 1.0)
    assert buttons.pressed[3:] == [PianoButton.VOLUME_UP] * 4


def test_velocity_never_borrows_a_held_note_key() -> None:
    sent: list[ScanCodeInput] = []
    sender = ScanCodeSender(sent.extend, lambda _: None, 0.0)
    sender.press([KEY_MAP[60]])
    sent.clear()
    for loudness in range(128):
        sender.set_velocity(loudness)
    assert sent
    assert all(item.scan_code != T_KEY for item in sent)


def test_blocked_buttons_are_reported_once_and_do_not_change_the_state() -> None:
    buttons = RecordingButtons(is_blocked=True)
    sender, messages = run_player(
        [
            (0, PlayerCommand.TRANSPOSE_UP),
            (1, PlayerCommand.TOGGLE_PAUSE),
            (5, PlayerCommand.QUIT),
        ],
        buttons=buttons,
    )
    assert len(sender.presses) == 2
    assert sum("could not be clicked" in message for message in messages) == 1


def test_transpose_hotkeys_are_ignored_outside_roblox() -> None:
    buttons = RecordingButtons()
    run_player(
        [
            (0, PlayerCommand.TRANSPOSE_UP),
            (2, PlayerCommand.TOGGLE_PAUSE),
            (5, PlayerCommand.QUIT),
        ],
        unfocused=(0, 1),
        buttons=buttons,
    )
    assert not buttons.transpose_presses


def test_position_stands_still_after_quitting() -> None:
    clock = FakeClock()
    sender = RecordingSender(clock)
    commands: list[tuple[float, PlayerRequest]] = [
        (0, PlayerCommand.TOGGLE_PAUSE),
        (0.5, PlayerCommand.QUIT),
    ]
    score = Score("Test", (Note(0, 60, 9),), (TempoChange(0, 60),))
    panel = PianoPanel(sender, RecordingButtons(), PianoState(), LoudnessMode.OFF)
    controls = ScriptedControls(clock, commands)
    player = Player(
        build_schedule(score, KEY_MAP), sender, panel, controls, clock, lambda _: None
    )
    player.run()
    clock.sleep(5)
    assert player.position_seconds == pytest.approx(0.5, abs=0.02)


@pytest.mark.parametrize("mode", [LoudnessMode.OFF, LoudnessMode.VELOCITY])
def test_other_loudness_modes_restore_a_lowered_volume(mode: LoudnessMode) -> None:
    buttons = RecordingButtons()
    state = PianoState(volume_percent=40)
    panel = PianoPanel(RecordingSender(FakeClock()), buttons, state, mode)
    panel.prepare_loudness(33, 1.0)
    assert buttons.pressed == [PianoButton.VOLUME_UP] * 4
    assert state.volume_percent == 100


@pytest.mark.parametrize("percent", [0, 20, 40, 80, 100])
def test_starting_finds_the_volume_the_piano_is_really_at(percent: int) -> None:
    piano = PianoVolume(percent)
    clock = FakeClock()
    sender = RecordingSender(clock)
    notes = (Note(0, 60, 1, 0, 49), Note(1, 62, 1, 0, 49), Note(2, 64, 1, 0, 112))
    score = Score("Test", notes, (TempoChange(0, 60),))
    panel = PianoPanel(sender, piano, PianoState(), LoudnessMode.VOLUME)
    controls = ScriptedControls(
        clock,
        [(0, PlayerCommand.TOGGLE_PAUSE), (0.5, PlayerCommand.QUIT)],
    )
    Player(build_schedule(score, KEY_MAP), sender, panel, controls, clock, lambda _: None).run()
    assert piano.percent == 40


def test_one_missed_volume_click_does_not_silence_the_softest_notes() -> None:
    piano = PianoVolume(100, missed_presses=frozenset({4}))
    panel = PianoPanel(RecordingSender(FakeClock()), piano, PianoState(), LoudnessMode.VOLUME)
    for loudness in (49, 112, 16):
        panel.prepare_loudness(loudness, 1.0)
    assert piano.percent > 0


def test_reaching_full_volume_makes_up_for_a_missed_click() -> None:
    piano = PianoVolume(100, missed_presses=frozenset({4}))
    panel = PianoPanel(RecordingSender(FakeClock()), piano, PianoState(), LoudnessMode.VOLUME)
    for loudness in (49, 112):
        panel.prepare_loudness(loudness, 1.0)
    assert piano.percent == 100
