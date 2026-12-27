#stellovate

from __future__ import annotations

import math
from fractions import Fraction
from xml.etree.ElementTree import Element

MAX_NUMBER = 1_000_000
MAX_DENOMINATOR = 10_080
SIGNED_PATHS = frozenset({"offset", "alter", "key/fifths"})


class MusicXmlError(ValueError):
    pass


def read_number(element: Element, path: str, default: str = "") -> Fraction:
    text = element.findtext(path, default)
    try:
        value = float(text)
    except ValueError as error:
        raise MusicXmlError(f"The MusicXML has an invalid {path}: {text[:40]!r}.") from error
    if not math.isfinite(value) or abs(value) > MAX_NUMBER:
        raise MusicXmlError(f"The MusicXML has an out-of-range {path}: {text[:40]!r}.")
    if value < 0 and path not in SIGNED_PATHS:
        raise MusicXmlError(f"The MusicXML has a negative {path}.")
    return Fraction(value).limit_denominator(MAX_DENOMINATOR)
