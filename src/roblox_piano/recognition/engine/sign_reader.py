#stellovate

from __future__ import annotations

from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
from typing import Any

from roblox_piano.recognition.engine.placed_notes import Token
from roblox_piano.recognition.engine.uncertain_signs import (
    SignChances,
    average_chances,
    choose_missed_signs,
    is_any_sign_uncertain,
)

CHORD = "chord"
LIFT_OUTPUT = 2
CACHES_START = 7
WHITE = 255
NUDGES = ((1.0, 5.0, 3.0), (0.97, 0.0, 4.0), (1.0, 8.0, -4.0))

numpy: Any = import_module("numpy")
onnxruntime: Any = import_module("onnxruntime")
cv2: Any = import_module("cv2")


class SessionRecorder:
    """Pass every run on to the engine's network and keep its opinion about the signs."""

    def __init__(self, session: Any) -> None:
        self.session = session
        self.lifts: list[Any] = []

    def run_with_iobinding(self, iobinding: Any) -> None:
        self.session.run_with_iobinding(iobinding=iobinding)
        self.lifts.append(iobinding.get_outputs()[LIFT_OUTPUT].numpy()[0, -1])


class SignReader:
    """Look again at staves where a sharp, flat or natural sign may have been missed."""

    def __init__(self, network: Any, picture_to_input: Any) -> None:
        self._network = network
        self._picture_to_input = picture_to_input
        self._config = network.config
        self._sign_names = {number: name for name, number in self._config.lift_vocab.items()}
        self._recorder = SessionRecorder(network.decoder.net)
        network.decoder.net = self._recorder

    def start_staff(self) -> None:
        self._recorder.lifts.clear()

    def add_missed_signs(self, image: Any, tokens: Sequence[Any]) -> None:
        first_look = [self._chances(lifts) for lifts in self._recorder.lifts[: len(tokens)]]
        noted = [SignChances(token, look) for token, look in zip(tokens, first_look, strict=True)]
        if self._network.decoder.fp16 or not is_any_sign_uncertain(noted):
            return
        contexts = [self._context(_nudge(image, *nudge)) for nudge in NUDGES]
        with ThreadPoolExecutor(len(contexts)) as pool:
            looks = [first_look, *pool.map(lambda context: self._reread(context, tokens), contexts)]
        voted = [
            SignChances(token, average_chances(token_looks))
            for token, *token_looks in zip(tokens, *looks, strict=True)
        ]
        for token, sign in choose_missed_signs(_split_chords(voted)):
            token.lift = sign

    def _context(self, image: Any) -> Any:
        return self._network.encoder.generate(self._picture_to_input(image=image)).astype(
            numpy.float32
        )

    def _reread(self, context: Any, tokens: Sequence[Token]) -> list[dict[str, float]]:
        """Ask the network about every sign again, with all other symbols already known."""
        config = self._config
        heads = config.decoder_heads
        empty = numpy.zeros((1, heads, 0, config.decoder_dim // heads), numpy.float32)
        caches = [onnxruntime.OrtValue.ortvalue_from_numpy(empty)] * (config.decoder_depth * 4)
        outputs = [output.name for output in self._recorder.session.get_outputs()]
        known: tuple[int, ...] = (1, 0, 0, 0, 0)
        looks = []
        for step, token in enumerate(tokens):
            seen = context if step == 0 else context[:, :1]
            inputs = self._inputs(step, known, seen, caches)
            results = self._recorder.session.run_with_ort_values(outputs, inputs)
            caches = results[CACHES_START:]
            looks.append(self._chances(results[LIFT_OUTPUT].numpy()[0, -1]))
            known = self._numbers_of(token)
        return looks

    def _inputs(
        self,
        step: int,
        known: tuple[int, ...],
        context: Any,
        caches: Sequence[Any],
    ) -> dict[str, Any]:
        names = ("rhythms", "pitchs", "lifts", "articulations", "slurs")
        arrays = {
            name: numpy.array([[number]], numpy.int64)
            for name, number in zip(names, known, strict=True)
        }
        arrays["cache_len"] = numpy.array([step], numpy.int64)
        arrays["context"] = context
        values = {
            name: onnxruntime.OrtValue.ortvalue_from_numpy(array) for name, array in arrays.items()
        }
        return values | {f"cache_in{index}": cache for index, cache in enumerate(caches)}

    def _numbers_of(self, token: Any) -> tuple[int, ...]:
        config = self._config
        return (
            config.rhythm_vocab[token.rhythm],
            config.pitch_vocab[token.pitch],
            config.lift_vocab[token.lift],
            config.articulation_vocab[token.articulation],
            config.slur_vocab[token.slur],
        )

    def _chances(self, lifts: Any) -> dict[str, float]:
        weights = numpy.exp(lifts - lifts.max())
        weights /= weights.sum()
        return {self._sign_names[number]: float(weight) for number, weight in enumerate(weights)}


def _split_chords(notes: Sequence[SignChances]) -> list[list[SignChances]]:
    chords: list[list[SignChances]] = []
    joins_last = False
    for note in notes:
        if note.token.rhythm == CHORD:
            joins_last = True
        elif joins_last and chords:
            chords[-1].append(note)
            joins_last = False
        else:
            chords.append([note])
    return chords


def _nudge(image: Any, scale: float, right: float, down: float) -> Any:
    move = numpy.float32([[scale, 0, right], [0, scale, down]])
    height, width = image.shape[:2]
    return cv2.warpAffine(image, move, (width, height), borderValue=(WHITE,) * 3)
