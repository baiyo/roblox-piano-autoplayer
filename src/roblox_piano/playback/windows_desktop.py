#stellovate

from __future__ import annotations

import ctypes
import sys
import time
from collections.abc import Sequence
from pathlib import PureWindowsPath
from types import TracebackType
from typing import Any

from roblox_piano.playback.button_spots import WindowSpot
from roblox_piano.playback.interfaces import PlayerCommand
from roblox_piano.playback.scan_code_sender import ScanCodeInput

INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_VIRTUALDESK = 0x4000
MOUSEEVENTF_ABSOLUTE = 0x8000
VIRTUAL_SCREEN_METRICS = (76, 77, 78, 79)
ABSOLUTE_RANGE = 65535
CLICK_GAP_SECONDS = 0.01
TOP_LEVEL_ANCESTOR = 2
PER_MONITOR_AWARE_V2 = -4
KEYEVENTF_SCANCODE = 0x0008
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_PATH_CAPACITY = 32768
KEY_IS_DOWN = 0x8000
TIMER_RESOLUTION_MILLISECONDS = 1

ROBLOX_PROCESS_NAMES = frozenset({"robloxplayerbeta.exe", "windows10universal.exe"})
HOTKEYS: dict[int, PlayerCommand] = {
    0x21: PlayerCommand.TRANSPOSE_UP,
    0x22: PlayerCommand.TRANSPOSE_DOWN,
    0x75: PlayerCommand.TOGGLE_PAUSE,
    0x76: PlayerCommand.STOP,
    0x77: PlayerCommand.QUIT,
}


class ScreenPoint(ctypes.Structure):
    _fields_ = [
        ("x", ctypes.c_int32),
        ("y", ctypes.c_int32),
    ]


class ScreenRect(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_int32),
        ("top", ctypes.c_int32),
        ("right", ctypes.c_int32),
        ("bottom", ctypes.c_int32),
    ]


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
    if key_input.is_extended:
        flags |= KEYEVENTF_EXTENDEDKEY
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
        self._previous_scaling: int | None = None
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
        self._user32.GetClientRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(ScreenRect)]
        self._user32.ClientToScreen.argtypes = [ctypes.c_void_p, ctypes.POINTER(ScreenPoint)]
        self._user32.WindowFromPoint.argtypes = [ScreenPoint]
        self._user32.WindowFromPoint.restype = ctypes.c_void_p
        self._user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        self._user32.GetAncestor.restype = ctypes.c_void_p
        self._user32.GetCursorPos.argtypes = [ctypes.POINTER(ScreenPoint)]
        self._user32.GetSystemMetrics.argtypes = [ctypes.c_int]
        self._user32.GetSystemMetrics.restype = ctypes.c_int
        self._user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        self._user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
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
        self._previous_scaling = self._user32.SetThreadDpiAwarenessContext(PER_MONITOR_AWARE_V2)
        self._winmm.timeBeginPeriod(TIMER_RESOLUTION_MILLISECONDS)
        return self

    def __exit__(
        self,
        error_type: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self._winmm.timeEndPeriod(TIMER_RESOLUTION_MILLISECONDS)
        self._user32.SetThreadDpiAwarenessContext(self._previous_scaling)

    def send_inputs(self, inputs: Sequence[ScanCodeInput]) -> None:
        self._send([build_native_input(key_input) for key_input in inputs])

    def _send(self, inputs: Sequence[NativeInput]) -> None:
        sent_count = self._user32.SendInput(
            len(inputs),
            (NativeInput * len(inputs))(*inputs),
            ctypes.sizeof(NativeInput),
        )
        if sent_count != len(inputs):
            raise OSError(
                "Windows blocked the key presses. If Roblox runs as administrator, "
                "run this program as administrator too."
            )

    def click_window(self, spot: WindowSpot) -> bool:
        origin, width, height = self._foreground_client_area()
        previous = self._cursor_position()
        target = ScreenPoint(
            origin.x + round(spot[0] * width),
            origin.y + round(spot[1] * height),
        )
        if not self._is_roblox_at(target):
            return False
        self._move_mouse(target)
        try:
            time.sleep(CLICK_GAP_SECONDS)
            if not self._is_roblox_at(target):
                return False
            self._send_mouse(MOUSEEVENTF_LEFTDOWN)
            try:
                time.sleep(CLICK_GAP_SECONDS)
            finally:
                self._send_mouse(MOUSEEVENTF_LEFTUP)
            time.sleep(CLICK_GAP_SECONDS)
        finally:
            self._move_mouse(previous)
        return True

    def _is_roblox_at(self, point: ScreenPoint) -> bool:
        if self._foreground_process_name() not in ROBLOX_PROCESS_NAMES:
            return False
        window = self._user32.GetAncestor(
            self._user32.WindowFromPoint(point),
            TOP_LEVEL_ANCESTOR,
        )
        return bool(window == self._user32.GetForegroundWindow())

    def pointed_window_spot(self) -> WindowSpot | None:
        origin, width, height = self._foreground_client_area()
        cursor = self._cursor_position()
        if width <= 0 or height <= 0:
            return None
        x = (cursor.x - origin.x) / width
        y = (cursor.y - origin.y) / height
        return (x, y) if 0 <= x <= 1 and 0 <= y <= 1 else None

    def _foreground_client_area(self) -> tuple[ScreenPoint, int, int]:
        window = self._user32.GetForegroundWindow()
        area = ScreenRect()
        origin = ScreenPoint(0, 0)
        self._user32.GetClientRect(window, ctypes.byref(area))
        self._user32.ClientToScreen(window, ctypes.byref(origin))
        return origin, area.right, area.bottom

    def _cursor_position(self) -> ScreenPoint:
        position = ScreenPoint()
        self._user32.GetCursorPos(ctypes.byref(position))
        return position

    def _move_mouse(self, point: ScreenPoint) -> None:
        left, top, width, height = map(self._user32.GetSystemMetrics, VIRTUAL_SCREEN_METRICS)
        self._send_mouse(
            MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK,
            round((point.x - left) * ABSOLUTE_RANGE / max(width - 1, 1)),
            round((point.y - top) * ABSOLUTE_RANGE / max(height - 1, 1)),
        )

    def _send_mouse(self, flags: int, x: int = 0, y: int = 0) -> None:
        mouse = MouseInput(x, y, 0, flags, 0, 0)
        self._send([NativeInput(INPUT_MOUSE, InputPayload(mouse=mouse))])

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
