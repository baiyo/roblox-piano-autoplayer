#stellovate

from __future__ import annotations

import ctypes
import sys
import tkinter as tk

SYSTEM_DPI_AWARE = 1
USE_DARK_TITLE_BAR = 20


def use_sharp_text() -> None:
    if sys.platform == "win32":
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(SYSTEM_DPI_AWARE)


def darken_title_bar(root: tk.Tk) -> None:
    if sys.platform == "win32":
        root.update_idletasks()
        is_dark = ctypes.c_int(1)
        user32 = ctypes.WinDLL("user32")
        user32.GetParent.argtypes = [ctypes.c_void_p]
        user32.GetParent.restype = ctypes.c_void_p
        ctypes.WinDLL("dwmapi").DwmSetWindowAttribute(
            ctypes.c_void_p(user32.GetParent(root.winfo_id())),
            USE_DARK_TITLE_BAR,
            ctypes.byref(is_dark),
            ctypes.sizeof(is_dark),
        )
