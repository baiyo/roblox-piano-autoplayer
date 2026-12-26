#stellovate

from __future__ import annotations

import sys
from importlib import import_module
from pathlib import Path

SOURCE_FOLDER = Path(__file__).resolve().parents[3]


def main() -> None:
    """Run the picture engine with extra checks which look at the picture again."""
    sys.path.append(str(SOURCE_FOLDER))
    import_module("roblox_piano.recognition.engine.engine_checks").add_checks()
    import_module("homr.main").main()


if __name__ == "__main__":
    main()
