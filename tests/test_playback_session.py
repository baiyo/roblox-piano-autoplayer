#stellovate

from roblox_piano.gui.playback_session import FOCUS_DELAY_SECONDS, SessionControls
from roblox_piano.playback.interfaces import PlayerCommand


class FakeDesktop:
    def __init__(self) -> None:
        self.is_focused = False
        self.hotkey: PlayerCommand | None = None

    def poll_command(self) -> PlayerCommand | None:
        hotkey, self.hotkey = self.hotkey, None
        return hotkey

    def is_target_focused(self) -> bool:
        return self.is_focused


class FakeClock:
    def __init__(self) -> None:
        self.time = 0.0

    def now(self) -> float:
        return self.time

    def sleep(self, seconds: float) -> None:
        self.time += seconds


def test_play_button_waits_for_roblox_then_starts_once() -> None:
    desktop, clock = FakeDesktop(), FakeClock()
    controls = SessionControls(desktop, clock)
    controls.request_play()
    clock.sleep(10)
    assert controls.poll_command() is None
    desktop.is_focused = True
    assert controls.poll_command() is None
    clock.sleep(FOCUS_DELAY_SECONDS)
    assert controls.poll_command() is PlayerCommand.TOGGLE_PAUSE
    assert controls.poll_command() is None


def test_hotkey_replaces_a_waiting_play_request() -> None:
    desktop, clock = FakeDesktop(), FakeClock()
    controls = SessionControls(desktop, clock)
    controls.request_play()
    desktop.is_focused = True
    desktop.hotkey = PlayerCommand.TOGGLE_PAUSE
    assert controls.poll_command() is PlayerCommand.TOGGLE_PAUSE
    clock.sleep(FOCUS_DELAY_SECONDS)
    assert controls.poll_command() is None


def test_stop_cancels_play_and_close_quits() -> None:
    desktop, clock = FakeDesktop(), FakeClock()
    controls = SessionControls(desktop, clock)
    desktop.is_focused = True
    controls.request_play()
    controls.request_stop()
    assert controls.poll_command() is PlayerCommand.STOP
    clock.sleep(FOCUS_DELAY_SECONDS)
    assert controls.poll_command() is None
    controls.request_close()
    assert controls.poll_command() is PlayerCommand.QUIT


def test_cancelled_play_does_not_start_when_roblox_is_clicked() -> None:
    desktop, clock = FakeDesktop(), FakeClock()
    controls = SessionControls(desktop, clock)
    controls.request_play()
    assert controls.is_waiting_to_play()
    controls.cancel_play()
    desktop.is_focused = True
    assert controls.poll_command() is None
    clock.sleep(FOCUS_DELAY_SECONDS)
    assert controls.poll_command() is None
    assert not controls.is_waiting_to_play()
