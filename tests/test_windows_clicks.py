#stellovate

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from roblox_piano.playback import windows_desktop
from roblox_piano.playback.windows_desktop import WindowsDesktop

ROBLOX_WINDOW = 11
OTHER_WINDOW = 22
SPOT = (0.5, 0.5)


@pytest.fixture
def user32(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    library = MagicMock()
    library.GetForegroundWindow.return_value = ROBLOX_WINDOW
    library.GetAncestor.return_value = ROBLOX_WINDOW
    library.GetSystemMetrics.return_value = 1920
    library.SendInput.return_value = 1
    library.SetThreadDpiAwarenessContext.return_value = 77
    monkeypatch.setattr(windows_desktop, "_load_library", lambda _: library)
    monkeypatch.setattr(windows_desktop.time, "sleep", lambda _: None)
    return library


def use_process(desktop: WindowsDesktop, name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(desktop, "_foreground_process_name", lambda: name)


def test_click_presses_releases_and_returns_the_cursor(
    user32: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    desktop = WindowsDesktop(allow_any_window=False)
    use_process(desktop, "robloxplayerbeta.exe", monkeypatch)
    assert desktop.click_window(SPOT)
    assert user32.SendInput.call_count == 4


@pytest.mark.parametrize("allow_any_window", [True, False])
def test_click_never_reaches_another_app(
    user32: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    allow_any_window: bool,
) -> None:
    desktop = WindowsDesktop(allow_any_window)
    use_process(desktop, "notepad.exe", monkeypatch)
    assert not desktop.click_window(SPOT)
    user32.SendInput.assert_not_called()


def test_click_is_refused_when_a_window_covers_the_button(
    user32: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    desktop = WindowsDesktop(allow_any_window=False)
    use_process(desktop, "robloxplayerbeta.exe", monkeypatch)
    user32.GetAncestor.return_value = OTHER_WINDOW
    assert not desktop.click_window(SPOT)
    user32.SendInput.assert_not_called()


def test_leaving_the_desktop_restores_the_scaling_of_the_thread(user32: MagicMock) -> None:
    with WindowsDesktop(allow_any_window=False):
        pass
    contexts = [call.args[0] for call in user32.SetThreadDpiAwarenessContext.call_args_list]
    assert contexts == [windows_desktop.PER_MONITOR_AWARE_V2, 77]
