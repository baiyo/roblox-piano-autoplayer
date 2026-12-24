#stellovate

from pathlib import Path

import pytest

from roblox_piano.playback.button_spots import (
    ButtonSpotsError,
    load_button_spots,
    save_button_spots,
)
from roblox_piano.playback.interfaces import PianoButton


def test_saved_spots_replace_the_built_in_ones(tmp_path: Path) -> None:
    path = tmp_path / "spots.json"
    built_in = load_button_spots(path)
    assert set(built_in) == set(PianoButton)
    moved = {**built_in, PianoButton.VOLUME_UP: (0.25, 0.5)}
    save_button_spots(moved, path)
    assert load_button_spots(path) == moved


@pytest.mark.parametrize("text", ["", "{}", "[]", '{"TRANSPOSE_UP": [2, 0]}'])
def test_damaged_spots_are_reported(tmp_path: Path, text: str) -> None:
    path = tmp_path / "spots.json"
    path.write_text(text)
    with pytest.raises(ButtonSpotsError):
        load_button_spots(path)
