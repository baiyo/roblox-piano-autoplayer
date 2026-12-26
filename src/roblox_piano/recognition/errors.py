#stellovate


class UnsupportedSheetError(ValueError):
    """The PDF opens, but its music has to be read as a picture."""


class UnreadablePdfError(ValueError):
    """No reader can get music out of this PDF."""


class ScannedPdfError(RuntimeError):
    pass
