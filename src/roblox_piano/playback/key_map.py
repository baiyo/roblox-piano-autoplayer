#stellovate

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from importlib import resources


class Modifier(Enum):
    SHIFT = "shift"
    CTRL = "ctrl"


@dataclass(frozen=True)
class KeyStroke:
    physical_key: str
    modifier: Modifier | None
    label: str

    @property
    def description(self) -> str:
        if self.modifier is None:
            return self.physical_key
        return f"{self.modifier.value}+{self.physical_key}"


KeyMap = Mapping[int, KeyStroke]


def _build_stroke(
    label: str,
    modifier: Modifier | None,
    shifted_symbols: Mapping[str, str],
) -> KeyStroke:
    if modifier is not None:
        return KeyStroke(label, modifier, f"<{label}>")
    if label in shifted_symbols:
        return KeyStroke(shifted_symbols[label], Modifier.SHIFT, label)
    if label.isupper():
        return KeyStroke(label.lower(), Modifier.SHIFT, label)
    return KeyStroke(label, None, label)


def load_key_map() -> KeyMap:
    layout_file = resources.files("roblox_piano.playback") / "data" / "key_layout.json"
    layout = json.loads(layout_file.read_text(encoding="utf-8"))
    key_map: dict[int, KeyStroke] = {}
    for section in layout["sections"]:
        modifier = Modifier(section["modifier"]) if section["modifier"] else None
        for offset, label in enumerate(section["labels"]):
            midi_pitch = section["first_midi_pitch"] + offset
            key_map[midi_pitch] = _build_stroke(label, modifier, layout["shifted_symbols"])
    return key_map
