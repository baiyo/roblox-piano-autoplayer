#stellovate

from __future__ import annotations

import json
from dataclasses import dataclass
from importlib import resources

Font = tuple[str, int]


@dataclass(frozen=True)
class Theme:
    window_width: int
    window_height: int
    minimum_height: int
    background: str
    surface: str
    raised: str
    hover: str
    text: str
    muted_text: str
    accent: str
    warning: str
    primary: str
    primary_hover: str
    primary_pressed: str
    primary_text: str
    white_key: str
    black_key: str
    hairline: str
    disabled_text: str
    unplayed: str
    title_font: Font
    strong_font: Font
    body_font: Font
    small_font: Font
    scale: float = 1.0

    def px(self, size: float) -> int:
        return round(size * self.scale)


def load_theme(scale: float = 1.0) -> Theme:
    source = resources.files("roblox_piano.gui") / "data" / "theme.json"
    values = json.loads(source.read_text(encoding="utf-8"))
    for name in ("title_font", "strong_font", "body_font", "small_font"):
        values[name] = tuple(values[name])
    return Theme(**values, scale=scale)
