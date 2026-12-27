#stellovate

from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass
from tkinter import ttk
from typing import Any

from roblox_piano.gui.rounded_image import rounded_image
from roblox_piano.gui.theme import Font, Theme

CONTROL_RADIUS = 8
FOCUS_WIDTH = 2
KEYCAP_RADIUS = 4
SCROLLBAR_WIDTH = 8

PRIMARY_BUTTON = "Primary.TButton"
BUTTON = "Plain.TButton"
SMALL_BUTTON = "Small.TButton"
QUIET_BUTTON = "Quiet.TButton"
CHOICE = "Choice.TRadiobutton"
SEARCH = "Search.TEntry"
SCROLLBAR = "List.Vertical.TScrollbar"
KEYCAP = "Keycap.TLabel"


@dataclass(frozen=True)
class ButtonLook:
    style: str
    fill: str
    hover: str
    pressed: str
    text: str
    font: Font
    padding: tuple[int, int]
    selected: str | None = None


class WidgetStyles:
    """Own the ttk styles and the images behind them, which Tk drops once unreferenced."""

    def __init__(self, root: tk.Misc, theme: Theme) -> None:
        self._root = root
        self._theme = theme
        self._style = ttk.Style(root)
        self._style.theme_use("clam")
        self._images: list[tk.PhotoImage] = []
        for look in self._button_looks():
            self._add_button(look)
        self._add_quiet_button()
        self._add_search()
        self._add_scrollbar()
        self._add_keycap()

    def _button_looks(self) -> tuple[ButtonLook, ...]:
        theme = self._theme
        return (
            ButtonLook(
                style=PRIMARY_BUTTON,
                fill=theme.primary,
                hover=theme.primary_hover,
                pressed=theme.primary_pressed,
                text=theme.primary_text,
                font=theme.strong_font,
                padding=(20, 8),
            ),
            ButtonLook(
                style=BUTTON,
                fill=theme.raised,
                hover=theme.hover,
                pressed=theme.surface,
                text=theme.text,
                font=theme.body_font,
                padding=(16, 8),
            ),
            ButtonLook(
                style=SMALL_BUTTON,
                fill=theme.raised,
                hover=theme.hover,
                pressed=theme.surface,
                text=theme.text,
                font=theme.small_font,
                padding=(8, 4),
            ),
            ButtonLook(
                style=CHOICE,
                fill=theme.background,
                hover=theme.surface,
                pressed=theme.raised,
                text=theme.muted_text,
                font=theme.small_font,
                padding=(8, 4),
                selected=theme.hover,
            ),
        )

    def _set_layout(self, style: str, *elements: str) -> None:
        """Nest the elements from the outside in."""
        layout: list[tuple[str, Any]] = [(elements[-1], {"sticky": "nsew"})]
        for element in reversed(elements[:-1]):
            layout = [(element, {"sticky": "nsew", "children": layout})]
        self._style.layout(style, layout)

    def _rounded(
        self,
        fill: str,
        is_focused: bool = False,
        radius: int = CONTROL_RADIUS,
    ) -> tk.PhotoImage:
        image = rounded_image(
            self._root,
            self._theme.px(radius),
            fill,
            self._theme.background,
            self._theme.accent if is_focused else None,
            self._theme.px(FOCUS_WIDTH),
        )
        self._images.append(image)
        return image

    def _add_button(self, look: ButtonLook) -> None:
        theme = self._theme
        element = f"{look.style}.shape"
        selected = look.selected or look.fill
        self._style.element_create(
            element,
            "image",
            self._rounded(look.fill),
            ("disabled", self._rounded(self._theme.surface)),
            ("pressed", self._rounded(look.pressed)),
            ("selected", "focus", self._rounded(selected, is_focused=True)),
            ("selected", self._rounded(selected)),
            ("focus", self._rounded(look.fill, is_focused=True)),
            ("active", self._rounded(look.hover)),
            border=theme.px(CONTROL_RADIUS),
            padding=0,
            sticky="nsew",
        )
        self._set_layout(look.style, element, "Button.padding", "Button.label")
        self._style.configure(
            look.style,
            background=theme.background,
            foreground=look.text,
            font=look.font,
            padding=tuple(theme.px(size) for size in look.padding),
            anchor="center",
        )
        self._style.map(
            look.style,
            background=[],
            foreground=[
                ("disabled", theme.disabled_text),
                ("selected", theme.text),
            ],
        )

    def _add_quiet_button(self) -> None:
        theme = self._theme
        self._set_layout(QUIET_BUTTON, "Button.padding", "Button.label")
        self._style.configure(
            QUIET_BUTTON,
            background=theme.background,
            foreground=theme.muted_text,
            font=theme.small_font,
            padding=(0, theme.px(4)),
            width=0,
        )
        self._style.map(
            QUIET_BUTTON,
            background=[("active", theme.background)],
            foreground=[
                ("focus", theme.accent),
                ("active", theme.text),
            ],
        )

    def _add_search(self) -> None:
        theme = self._theme
        self._style.element_create(
            "Search.shape",
            "image",
            self._rounded(theme.surface),
            ("focus", self._rounded(theme.surface, is_focused=True)),
            border=theme.px(CONTROL_RADIUS),
            padding=0,
            sticky="nsew",
        )
        self._set_layout(SEARCH, "Search.shape", "Entry.padding", "Entry.textarea")
        self._style.configure(
            SEARCH,
            foreground=theme.text,
            fieldbackground=theme.surface,
            insertcolor=theme.text,
            selectbackground=theme.hover,
            selectforeground=theme.text,
            padding=(theme.px(12), theme.px(8)),
        )

    def _add_scrollbar(self) -> None:
        theme = self._theme
        radius = SCROLLBAR_WIDTH // 2
        self._style.element_create(
            "List.thumb",
            "image",
            self._rounded(theme.raised, radius=radius),
            ("disabled", self._rounded(theme.background, radius=radius)),
            ("active", self._rounded(theme.unplayed, radius=radius)),
            border=theme.px(radius),
            padding=0,
            sticky="nsew",
        )
        self._set_layout(SCROLLBAR, "Vertical.Scrollbar.trough", "List.thumb")
        self._style.configure(
            SCROLLBAR,
            troughcolor=theme.background,
            bordercolor=theme.background,
            troughborderwidth=0,
            borderwidth=0,
            relief="flat",
        )

    def _add_keycap(self) -> None:
        theme = self._theme
        self._style.element_create(
            "Keycap.shape",
            "image",
            self._rounded(theme.raised, radius=KEYCAP_RADIUS),
            border=theme.px(KEYCAP_RADIUS),
            padding=0,
            sticky="nsew",
        )
        self._set_layout(KEYCAP, "Keycap.shape", "Label.padding", "Label.label")
        self._style.configure(
            KEYCAP,
            background=theme.raised,
            foreground=theme.text,
            font=theme.small_font,
            padding=(theme.px(4), theme.px(2)),
        )
