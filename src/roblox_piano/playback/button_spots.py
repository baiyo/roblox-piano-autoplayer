#stellovate

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path

from roblox_piano.playback.interfaces import PianoButton

WindowSpot = tuple[float, float]
ButtonSpots = dict[PianoButton, WindowSpot]


class ButtonSpotsError(ValueError):
    pass


def load_button_spots(saved_path: Path) -> ButtonSpots:
    if saved_path.is_file():
        return _parse_spots(saved_path.read_text(encoding="utf-8"))
    source = resources.files("roblox_piano.playback") / "data" / "button_spots.json"
    return _parse_spots(source.read_text(encoding="utf-8"))


def save_button_spots(spots: ButtonSpots, path: Path) -> None:
    document = {button.name: list(spot) for button, spot in spots.items()}
    path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")


def _parse_spots(text: str) -> ButtonSpots:
    try:
        document = json.loads(text)
        return {button: _parse_spot(document[button.name]) for button in PianoButton}
    except (ValueError, KeyError, TypeError) as error:
        raise ButtonSpotsError("The saved piano button spots are damaged. Set them again.") from error


def _parse_spot(value: list[float]) -> WindowSpot:
    x, y = (float(number) for number in value)
    if not (0 <= x <= 1 and 0 <= y <= 1):
        raise ValueError("A button spot must be inside the window.")
    return x, y
