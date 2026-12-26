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
    is_staccato: bool = False
    is_accented: bool = False
    has_trill: bool = False
    trill_semitones: int = 0
    arpeggio: int | None = None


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
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class PlacedHead:
    offset: Fraction
    duration: Fraction
    midi_pitch: int
    head: NoteHead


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
