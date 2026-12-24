#stellovate

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from roblox_piano.playback.button_spots import ButtonSpots
from roblox_piano.playback.interfaces import Clock, PianoButtons, PlayerControls
from roblox_piano.playback.piano_buttons import ArrowKeyButtons, ButtonMethod, MouseButtons
from roblox_piano.playback.piano_panel import LoudnessMode, PianoPanel, PianoState
from roblox_piano.playback.player import Player
from roblox_piano.playback.scan_code_sender import DEFAULT_MODIFIER_GAP_SECONDS, ScanCodeSender
from roblox_piano.playback.scheduler import Schedule
from roblox_piano.playback.windows_desktop import WindowsDesktop


@dataclass(frozen=True)
class PianoSettings:
    button_spots: ButtonSpots
    button_method: ButtonMethod = ButtonMethod.MOUSE
    loudness_mode: LoudnessMode = LoudnessMode.VOLUME
    modifier_gap_seconds: float = DEFAULT_MODIFIER_GAP_SECONDS


def build_player(
    schedule: Schedule,
    desktop: WindowsDesktop,
    controls: PlayerControls,
    clock: Clock,
    piano: PianoState,
    settings: PianoSettings,
    report: Callable[[str], None],
) -> Player:
    sender = ScanCodeSender(desktop.send_inputs, clock.sleep, settings.modifier_gap_seconds)
    buttons: PianoButtons = ArrowKeyButtons(desktop.send_inputs)
    if settings.button_method is ButtonMethod.MOUSE:
        buttons = MouseButtons(desktop.click_window, settings.button_spots)
    panel = PianoPanel(sender, buttons, piano, settings.loudness_mode)
    return Player(schedule, sender, panel, controls, clock, report)
