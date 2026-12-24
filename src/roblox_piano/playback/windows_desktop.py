#stellovate

from __future__ import annotations

import ctypes
import sys
from collections.abc import Sequence
from pathlib import PureWindowsPath
from types import TracebackType
from typing import Any

from roblox_piano.playback.interfaces import PlayerCommand
from roblox_piano.playback.scan_code_sender import ScanCodeInput

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_PATH_CAPACITY = 32768
KEY_IS_DOWN = 0x8000
TIMER_RESOLUTION_MILLISECONDS = 1

ROBLOX_PROCESS_NAMES = frozenset({"robloxplayerbeta.exe", "windows10universal.exe"})
HOTKEYS: dict[int, PlayerCommand] = {
    0x75: PlayerCommand.TOGGLE_PAUSE,
    0x76: PlayerCommand.STOP,
    0x77: PlayerCommand.QUIT,
}


class MouseInput(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_int32),
        ("dy", ctypes.c_int32),
        ("mouse_data", ctypes.c_uint32),
        ("flags", ctypes.c_uint32),
        ("time", ctypes.c_uint32),
        ("extra_info", ctypes.c_size_t),
    ]


class KeyboardInput(ctypes.Structure):
    _fields_ = [
        ("virtual_key", ctypes.c_uint16),
        ("scan_code", ctypes.c_uint16),
        ("flags", ctypes.c_uint32),
        ("time", ctypes.c_uint32),
        ("extra_info", ctypes.c_size_t),
    ]


class InputPayload(ctypes.Union):
    _fields_ = [
        ("mouse", MouseInput),
        ("keyboard", KeyboardInput),
    ]


class NativeInput(ctypes.Structure):
    _fields_ = [
        ("kind", ctypes.c_uint32),
        ("payload", InputPayload),
    ]


def build_native_input(key_input: ScanCodeInput) -> NativeInput:
    flags = KEYEVENTF_SCANCODE
    if not key_input.is_down:
        flags |= KEYEVENTF_KEYUP
    keyboard = KeyboardInput(0, key_input.scan_code, flags, 0, 0)
    return NativeInput(INPUT_KEYBOARD, InputPayload(keyboard=keyboard))


def _load_library(name: str) -> Any:
    if sys.platform != "win32":
        raise OSError("Playing needs Windows. Use --dry-run to preview on this computer.")
    return ctypes.WinDLL(name)


class WindowsDesktop:
    def __init__(self, allow_any_window: bool) -> None:
        self._allow_any_window = allow_any_window
        self._hotkeys_down: set[int] = set()
        self._user32 = _load_library("user32")
        self._kernel32 = _load_library("kernel32")
        self._winmm = _load_library("winmm")
        self._declare_signatures()

    def _declare_signatures(self) -> None:
        self._user32.SendInput.argtypes = [
            ctypes.c_uint32,
            ctypes.POINTER(NativeInput),
            ctypes.c_int,
        ]
        self._user32.SendInput.restype = ctypes.c_uint32
        self._user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
        self._user32.GetAsyncKeyState.restype = ctypes.c_int16
        self._user32.GetForegroundWindow.argtypes = []
        self._user32.GetForegroundWindow.restype = ctypes.c_void_p
        self._user32.GetWindowThreadProcessId.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_uint32),
        ]
        self._user32.GetWindowThreadProcessId.restype = ctypes.c_uint32
        self._kernel32.OpenProcess.argtypes = [
            ctypes.c_uint32,
            ctypes.c_int,
            ctypes.c_uint32,
        ]
        self._kernel32.OpenProcess.restype = ctypes.c_void_p
        self._kernel32.QueryFullProcessImageNameW.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_wchar_p,
            ctypes.POINTER(ctypes.c_uint32),
        ]
        self._kernel32.QueryFullProcessImageNameW.restype = ctypes.c_int
        self._kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        self._kernel32.CloseHandle.restype = ctypes.c_int

    def __enter__(self) -> WindowsDesktop:
        self._winmm.timeBeginPeriod(TIMER_RESOLUTION_MILLISECONDS)
        return self

    def __exit__(
        self,
        error_type: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self._winmm.timeEndPeriod(TIMER_RESOLUTION_MILLISECONDS)

    def send_inputs(self, inputs: Sequence[ScanCodeInput]) -> None:
        native_inputs = (NativeInput * len(inputs))(*map(build_native_input, inputs))
        sent_count = self._user32.SendInput(
            len(inputs),
            native_inputs,
            ctypes.sizeof(NativeInput),
        )
        if sent_count != len(inputs):
            raise OSError(
                "Windows blocked the key presses. If Roblox runs as administrator, "
                "run this program as administrator too."
            )

    def poll_command(self) -> PlayerCommand | None:
        newly_pressed: PlayerCommand | None = None
        for virtual_key, command in HOTKEYS.items():
            is_down = bool(self._user32.GetAsyncKeyState(virtual_key) & KEY_IS_DOWN)
            if not is_down:
                self._hotkeys_down.discard(virtual_key)
            elif virtual_key not in self._hotkeys_down:
                self._hotkeys_down.add(virtual_key)
                newly_pressed = command
        return newly_pressed

    def is_target_focused(self) -> bool:
        if self._allow_any_window:
            return True
        return self._foreground_process_name() in ROBLOX_PROCESS_NAMES

    def _foreground_process_name(self) -> str:
        process_id = ctypes.c_uint32()
        window = self._user32.GetForegroundWindow()
        self._user32.GetWindowThreadProcessId(window, ctypes.byref(process_id))
        process = self._kernel32.OpenProcess(
            PROCESS_QUERY_LIMITED_INFORMATION,
            False,
            process_id.value,
        )
        if not process:
            return ""
        try:
            path = ctypes.create_unicode_buffer(PROCESS_PATH_CAPACITY)
            path_length = ctypes.c_uint32(PROCESS_PATH_CAPACITY)
            found = self._kernel32.QueryFullProcessImageNameW(
                process,
                0,
                path,
                ctypes.byref(path_length),
            )
        finally:
            self._kernel32.CloseHandle(process)
        return PureWindowsPath(path.value).name.lower() if found else ""
