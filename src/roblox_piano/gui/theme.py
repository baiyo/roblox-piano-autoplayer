#stellovate

from __future__ import annotations

import json
from dataclasses import dataclass
from importlib import resources


@dataclass(frozen=True)
class Theme:
    window_width: int
    window_height: int
    background: str
    surface: str
    selected: str
    text: str
    muted_text: str
    accent: str
    accent_text: str
    title_font: tuple[str, int]
    body_font: tuple[str, int]
    small_font: tuple[str, int]


def load_theme() -> Theme:
    source = resources.files("roblox_piano.gui") / "data" / "theme.json"
    values = json.loads(source.read_text(encoding="utf-8"))
    for name in ("title_font", "body_font", "small_font"):
        values[name] = tuple(values[name])
    return Theme(**values)
