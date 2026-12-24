#stellovate

from __future__ import annotations

import json
import sys
from importlib import import_module
from typing import Any

RENDER_DPIS = (200, 300)
PDF_UNITS_PER_INCH = 72
OPENING_PAGE_PART = 0.4
INK_THRESHOLD = 0.75


def _ink_rows(page: Any, box: Any) -> list[str]:
    left, top = box.min(axis=0)
    right, bottom = box.max(axis=0)
    height = bottom - top
    crop = page[
        max(0, int(top - 0.5 * height)) : int(bottom + 0.5 * height),
        max(0, int(left - 1.5 * height)) : int(right + 0.2 * height),
    ].mean(axis=2)
    darkest, lightest = float(crop.min()), float(crop.max())
    threshold = darkest + INK_THRESHOLD * (lightest - darkest)
    return ["".join("#" if value < threshold else "." for value in row) for row in crop]


def main() -> None:
    """Print every text with an equals sign near the top of the first page as JSON."""
    numpy = import_module("numpy")
    page = import_module("pypdfium2").PdfDocument(sys.argv[1])[0]
    read_text = import_module("rapidocr").RapidOCR()
    renders = []
    for dpi in RENDER_DPIS:
        picture = page.render(scale=dpi / PDF_UNITS_PER_INCH).to_pil().convert("RGB")
        opening = numpy.array(picture)[: int(picture.height * OPENING_PAGE_PART)]
        found = read_text(opening)
        texts = found.txts or ()
        boxes = found.boxes if texts else ()
        scores = found.scores or ()
        renders.append(
            [
                {
                    "text": text,
                    "certainty": float(score),
                    "ink": _ink_rows(opening, box),
                }
                for box, text, score in zip(boxes, texts, scores)
                if "=" in text
            ]
        )
    print(json.dumps(renders))


if __name__ == "__main__":
    main()
