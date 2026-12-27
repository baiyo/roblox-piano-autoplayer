#stellovate

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from fractions import Fraction

from roblox_piano.recognition.geometry import Box


class StemDirection(Enum):
    NONE = 0
    UP = 1
    DOWN = -1


class MarkKind(Enum):
    TEMPO = "tempo"
    SLOW_DOWN = "slow down"
    SPEED_UP = "speed up"
    RESTORE = "restore"
    FIRST_TEMPO = "first tempo"
    DYNAMIC = "dynamic"
    STRONG_ACCENT = "strong accent"
    LOUDER = "louder"
    SOFTER = "softer"
    LOUDNESS_CHANGE_END = "loudness change end"
    LOUDER_TEXT = "louder text"
    SOFTER_TEXT = "softer text"
    HOLD = "hold"
    PEDAL_DOWN = "pedal down"
    PEDAL_UP = "pedal up"
    PEDAL_CONTINUES = "pedal continues"
    SWING = "swing"
    STRAIGHT = "straight"
    PAUSE = "pause"
    SOFT_PEDAL_DOWN = "soft pedal down"
    SOFT_PEDAL_UP = "soft pedal up"


class Ornament(Enum):
    TRILL = "trill"
    UPPER_MORDENT = "upper mordent"
    LOWER_MORDENT = "lower mordent"
    TURN = "turn"
    INVERTED_TURN = "inverted turn"
    DELAYED_TURN = "delayed turn"
    DELAYED_INVERTED_TURN = "delayed inverted turn"


@dataclass(eq=False)
class NoteHead:
    box: Box
    staff: int
    position: int
    base_duration: Fraction
    is_grace: bool
    accidental: int | None = None
    starts_tie: bool = False
    ends_tie: bool = False
    is_slurred: bool = False
    is_silent: bool = False
    has_slash: bool = False
    is_staccato: bool = False
    is_staccatissimo: bool = False
    is_tenuto: bool = False
    is_accented: bool = False
    is_marcato: bool = False
    ends_early: bool = False
    ornament: Ornament | None = None
    sign_above: int | None = None
    sign_below: int | None = None
    semitones_above: int = 0
    semitones_below: int = 0
    tremolo_strokes: int = 0
    slides_to: NoteHead | None = None
    arpeggio: int | None = None
    is_rolled_down: bool = False
    tie_lane: int | None = None

    @property
    def lane(self) -> int:
        """Ties join notes on one staff, or in one instrument when the file says so."""
        return self.staff if self.tie_lane is None else self.tie_lane


@dataclass(eq=False)
class Event:
    x: float
    staff: int
    duration: Fraction
    heads: tuple[NoteHead, ...] = ()
    stem: StemDirection = StemDirection.NONE
    beams: frozenset[int] = frozenset()
    is_grace: bool = False
    fills_measure: bool = False

    @property
    def is_stemless(self) -> bool:
        return self.stem is StemDirection.NONE

    @property
    def stem_x(self) -> float:
        if self.stem is StemDirection.UP and self.heads:
            return self.x + self.heads[0].box.width
        return self.x


@dataclass(frozen=True)
class Clef:
    x: float
    staff: int
    reference_step: int
    reference_position: int
    is_percussion: bool = False

    def step_at(self, position: int) -> int:
        return self.reference_step + position - self.reference_position


@dataclass(frozen=True)
class Accidental:
    box: Box
    staff: int
    position: int
    alteration: int


@dataclass(frozen=True)
class TimeSignature:
    x: float
    quarters: Fraction


@dataclass(frozen=True)
class Tuplet:
    staff: int
    x0: float
    x1: float
    count: int
    beam: int | None = None
    members: frozenset[Event] = frozenset()


@dataclass(frozen=True)
class Tremolo:
    first: Event
    second: Event
    unit: Fraction


@dataclass(frozen=True)
class OctaveShift:
    staff: int
    x0: float
    x1: float
    semitones: int


@dataclass(frozen=True)
class Barline:
    x: float
    ends_repeat: bool = False
    starts_repeat: bool = False


@dataclass(frozen=True)
class Volta:
    x0: float
    x1: float
    passes: frozenset[int]


@dataclass(frozen=True)
class BarRepeat:
    """A simile sign: this staff plays again what it played `distance` bars before."""

    x: float
    staff: int
    distance: int


@dataclass(frozen=True)
class LongRest:
    x: float
    bars: int


@dataclass(frozen=True)
class Mark:
    x: float
    kind: MarkKind
    quarter_bpm: float | None = None
    staff: int | None = None
    loudness: int | None = None
    is_estimated: bool = False


class NavigationKind(Enum):
    SEGNO = "segno"
    CODA = "coda"
    TO_CODA = "to coda"
    DAL_SEGNO = "dal segno"
    DA_CAPO = "da capo"
    FINE = "fine"


@dataclass(frozen=True)
class NavigationMark:
    kind: NavigationKind
    box: Box


@dataclass
class SystemNotation:
    staff_count: int
    space: float
    x0: float
    x1: float
    barlines: list[Barline] = field(default_factory=list)
    clefs: list[Clef] = field(default_factory=list)
    accidentals: list[Accidental] = field(default_factory=list)
    time_signatures: list[TimeSignature] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    tuplets: list[Tuplet] = field(default_factory=list)
    tremolos: list[Tremolo] = field(default_factory=list)
    octave_shifts: list[OctaveShift] = field(default_factory=list)
    voltas: list[Volta] = field(default_factory=list)
    marks: list[Mark] = field(default_factory=list)
    navigation: list[NavigationMark] = field(default_factory=list)
    bar_repeats: list[BarRepeat] = field(default_factory=list)
    long_rests: list[LongRest] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class GracePlace:
    """Where a grace note stands in the row that leads to the note it decorates.

    A leaning grace note takes `leaning_length` away from that note.
    """

    steps_before: int
    staff: int
    decorated: tuple[NoteHead, ...] = ()
    leaning_length: Fraction = Fraction(0)


@dataclass(frozen=True)
class PlacedHead:
    """A grace note has the offset of the note it leads to and no length of its own."""

    offset: Fraction
    duration: Fraction
    midi_pitch: int
    head: NoteHead
    grace: GracePlace | None = None


@dataclass
class Measure:
    length: Fraction
    heads: list[PlacedHead] = field(default_factory=list)
    marks: list[tuple[Fraction, Mark]] = field(default_factory=list)
    starts_repeat: bool = False
    ends_repeat: bool = False
    repeat_times: int = 2
    passes: frozenset[int] = frozenset()
    navigation: frozenset[NavigationKind] = frozenset()
