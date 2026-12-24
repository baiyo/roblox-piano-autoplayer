#stellovate

from __future__ import annotations

from collections.abc import Sequence

from roblox_piano.recognition.arpeggio_finder import ArpeggioFinder
from roblox_piano.recognition.articulation_finder import ArticulationFinder
from roblox_piano.recognition.dynamics_finder import DynamicsFinder
from roblox_piano.recognition.expression_area import ExpressionArea
from roblox_piano.recognition.notation import SystemNotation
from roblox_piano.recognition.page_shapes import Segment, Shape
from roblox_piano.recognition.pedal_finder import PedalFinder
from roblox_piano.recognition.slur_finder import SlurFinder
from roblox_piano.recognition.staves import System


class ExpressionFinder:
    def __init__(
        self,
        shapes: Sequence[Shape],
        segments: Sequence[Segment],
        system: System,
        notation: SystemNotation,
    ) -> None:
        self._area = ExpressionArea(shapes, segments, system, notation)

    def find(self) -> list[Shape]:
        if not self._area.note_events:
            return []
        dynamics = DynamicsFinder(self._area)
        dynamics.find_dynamics()
        dynamics.find_hairpins()
        articulations = ArticulationFinder(self._area)
        fermatas = articulations.find_fermatas()
        articulations.find_articulations(fermatas)
        pedals = PedalFinder(self._area)
        pedals.find_signs()
        pedals.find_lines()
        ArpeggioFinder(self._area).find()
        articulations.find_staccato_dots(fermatas)
        SlurFinder(self._area).find()
        return self._area.used_shapes
