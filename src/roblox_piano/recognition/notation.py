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
    def is_rest(self) -> bool:
        return not self.heads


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
    octave_shifts: list[OctaveShift] = field(default_factory=list)
    voltas: list[Volta] = field(default_factory=list)
    marks: list[Mark] = field(default_factory=list)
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
    passes: frozenset[int] = frozenset()
