#stellovate

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Sequence
from pathlib import Path
from tkinter import ttk
from tkinter.font import Font as TkFont

from roblox_piano.gui.fitted_text import fit_text
from roblox_piano.gui.rounded_image import rounded_image
from roblox_piano.gui.theme import Theme
from roblox_piano.gui.widget_styles import CONTROL_RADIUS, SCROLLBAR
from roblox_piano.library.song_name import parse_song_name

ROW_HEIGHT = 48
ROW_PADDING = 12
SELECTION_MARK_WIDTH = 4
SELECTION_MARK_HEIGHT = 24
LINE_OFFSET = 10
WHEEL_NOTCH = 120


class SongList:
    def __init__(
        self,
        parent: tk.Misc,
        theme: Theme,
        on_select: Callable[[Path], None],
        on_play: Callable[[], None],
    ) -> None:
        self._theme = theme
        self._on_select = on_select
        self._songs: tuple[Path, ...] = ()
        self._selected: Path | None = None
        self._hovered: int | None = None
        self._empty_message = ""
        self._row_shapes: dict[bool, tk.PhotoImage] = {}
        self._row_shape_width = 0
        self._title_font = TkFont(parent, font=theme.body_font)
        self._credit_font = TkFont(parent, font=theme.small_font)
        self._row_height = theme.px(ROW_HEIGHT)
        self.frame = tk.Frame(parent, background=theme.background)
        scrollbar = ttk.Scrollbar(self.frame, style=SCROLLBAR)
        scrollbar.pack(side="right", fill="y", padx=(theme.px(4), 0))
        self._canvas = tk.Canvas(
            self.frame,
            width=1,
            height=1,
            background=theme.background,
            highlightthickness=0,
            takefocus=True,
            yscrollincrement=1,
            yscrollcommand=scrollbar.set,
        )
        self._canvas.pack(side="left", fill="both", expand=True)
        scrollbar.configure(command=self._canvas.yview)
        self._bind_events(on_play)

    def _bind_events(self, on_play: Callable[[], None]) -> None:
        canvas = self._canvas
        canvas.bind("<Configure>", lambda _: self._resize())
        canvas.bind("<FocusIn>", lambda _: self._draw())
        canvas.bind("<FocusOut>", lambda _: self._draw())
        canvas.bind("<Motion>", lambda event: self._hover(self._index_at(event.y)))
        canvas.bind("<Leave>", lambda _: self._hover(None))
        canvas.bind("<Button-1>", self._select_clicked)
        canvas.bind("<Double-Button-1>", lambda _: on_play())
        canvas.bind("<Return>", lambda _: on_play())
        canvas.bind("<Up>", lambda _: self.move_selection(-1))
        canvas.bind("<Down>", lambda _: self.move_selection(1))
        canvas.bind("<MouseWheel>", lambda event: self._scroll(-event.delta / WHEEL_NOTCH))
        canvas.bind("<Button-4>", lambda _: self._scroll(-1))
        canvas.bind("<Button-5>", lambda _: self._scroll(1))

    def show(self, songs: Sequence[Path], empty_message: str) -> None:
        self._songs = tuple(songs)
        self._empty_message = empty_message
        self._hovered = None
        self._draw()
        self._canvas.yview_moveto(0)
        self._reveal_selection()

    def select(self, index: int) -> None:
        self._selected = self._songs[index]
        self._draw()
        self._reveal_selection()
        self._on_select(self._selected)

    def take_focus(self) -> None:
        self._canvas.focus_set()
        if self._songs and self._selected not in self._songs:
            self.select(0)

    def move_selection(self, steps: int) -> None:
        if not self._songs:
            return
        self._canvas.focus_set()
        if self._selected not in self._songs:
            self.select(0)
            return
        index = self._songs.index(self._selected) + steps
        if 0 <= index < len(self._songs):
            self.select(index)

    def _select_clicked(self, event: tk.Event[tk.Canvas]) -> None:
        self._canvas.focus_set()
        index = self._index_at(event.y)
        if index is not None and self._songs[index] != self._selected:
            self.select(index)

    def _index_at(self, y: int) -> int | None:
        index = int(self._canvas.canvasy(y) // self._row_height)
        return index if 0 <= index < len(self._songs) else None

    def _resize(self) -> None:
        self._draw()
        self._reveal_selection()

    def _hover(self, index: int | None) -> None:
        if index != self._hovered:
            self._hovered = index
            self._draw()

    def _scroll(self, rows: float) -> None:
        first, last = self._canvas.yview()
        if last - first < 1:
            self._canvas.yview_scroll(round(rows * self._row_height), "units")

    def _reveal_selection(self) -> None:
        if self._selected not in self._songs:
            return
        top = self._songs.index(self._selected) * self._row_height
        height = self._canvas.winfo_height()
        view_top = self._canvas.canvasy(0)
        total = len(self._songs) * self._row_height
        if top < view_top:
            self._canvas.yview_moveto(top / total)
        elif top + self._row_height > view_top + height:
            self._canvas.yview_moveto((top + self._row_height - height) / total)

    def _draw(self) -> None:
        canvas, theme = self._canvas, self._theme
        width = canvas.winfo_width()
        if width <= 1:
            return
        canvas.delete("all")
        canvas.configure(scrollregion=(0, 0, width, len(self._songs) * self._row_height))
        if not self._songs:
            canvas.create_text(
                width / 2,
                canvas.winfo_height() / 2,
                text=self._empty_message,
                font=theme.body_font,
                fill=theme.muted_text,
                width=width - theme.px(48),
                justify="center",
            )
        for index, song in enumerate(self._songs):
            self._draw_row(index, song, width)

    def _draw_row(self, index: int, song: Path, width: int) -> None:
        canvas, theme = self._canvas, self._theme
        top = index * self._row_height
        middle = top + self._row_height / 2
        is_selected = song == self._selected
        if is_selected or index == self._hovered:
            canvas.create_image(0, top, image=self._row_shape(width, is_selected), anchor="nw")
        if is_selected:
            has_focus = canvas.focus_get() is canvas
            canvas.create_rectangle(
                0,
                middle - theme.px(SELECTION_MARK_HEIGHT) / 2,
                theme.px(SELECTION_MARK_WIDTH),
                middle + theme.px(SELECTION_MARK_HEIGHT) / 2,
                fill=theme.accent if has_focus else theme.primary,
                width=0,
            )
        name = parse_song_name(song.stem)
        left = theme.px(ROW_PADDING)
        available = width - 2 * left
        title_middle = middle - theme.px(LINE_OFFSET) if name.credit else middle
        canvas.create_text(
            left,
            title_middle,
            text=fit_text(name.title, self._title_font, available),
            font=theme.body_font,
            fill=theme.text,
            anchor="w",
        )
        if name.credit:
            canvas.create_text(
                left,
                middle + theme.px(LINE_OFFSET),
                text=fit_text(name.credit, self._credit_font, available),
                font=theme.small_font,
                fill=theme.muted_text,
                anchor="w",
            )

    def _row_shape(self, width: int, is_selected: bool) -> tk.PhotoImage:
        theme = self._theme
        if width != self._row_shape_width:
            self._row_shapes.clear()
            self._row_shape_width = width
        if is_selected not in self._row_shapes:
            self._row_shapes[is_selected] = rounded_image(
                self._canvas,
                theme.px(CONTROL_RADIUS),
                theme.raised if is_selected else theme.surface,
                theme.background,
                width=width,
                height=self._row_height,
            )
        return self._row_shapes[is_selected]
