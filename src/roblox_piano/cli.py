#stellovate

from __future__ import annotations

import argparse
import io
import math
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from roblox_piano.library.sheet_loader import SheetError, SheetLoader
from roblox_piano.playback.button_spots import ButtonSpotsError, load_button_spots
from roblox_piano.playback.key_map import load_key_map
from roblox_piano.playback.piano_buttons import ButtonMethod
from roblox_piano.playback.piano_link import PianoSettings, build_player
from roblox_piano.playback.piano_panel import LoudnessMode, PianoState
from roblox_piano.playback.scan_code_sender import DEFAULT_MODIFIER_GAP_SECONDS
from roblox_piano.playback.scheduler import (
    DEFAULT_HUMANISE_SECONDS,
    KeyAction,
    Schedule,
    ScheduleOptions,
    build_schedule,
)
from roblox_piano.playback.system_clock import SystemClock
from roblox_piano.playback.text_sheet import format_text_sheet
from roblox_piano.playback.windows_desktop import WindowsDesktop
from roblox_piano.score.midi import save_midi
from roblox_piano.score.model import Score
from roblox_piano.score.storage import save_score

DEFAULT_SONGS_FOLDER = Path("songs")
BUTTON_SPOTS_PATH = Path("piano_buttons.json")
CACHE_FOLDER = Path(".song_cache")


def _number_between(minimum: float, maximum: float) -> Callable[[str], float]:
    def parse(text: str) -> float:
        try:
            value = float(text)
        except ValueError as error:
            raise argparse.ArgumentTypeError(f"{text!r} is not a number") from error
        if not math.isfinite(value) or not minimum <= value <= maximum:
            raise argparse.ArgumentTypeError(f"must be from {minimum:g} to {maximum:g}")
        return value

    return parse


def _semitones(text: str) -> int:
    value = _number_between(-48, 48)(text)
    if not value.is_integer():
        raise argparse.ArgumentTypeError("must be a whole number")
    return int(value)


def _print_summary(score: Score) -> None:
    print(f"{score.title}: {len(score.notes)} notes")
    for warning in score.warnings:
        print(f"Warning: {warning}")


def _load_sheet(path: Path) -> Score:
    loader = SheetLoader(CACHE_FOLDER)
    try:
        return loader.load(path, _print_progress)
    finally:
        loader.close()


def _print_progress(message: str) -> None:
    print(message, file=sys.stderr)


def _print_schedule(schedule: Schedule) -> None:
    for event in schedule.events:
        action = "press" if event.action is KeyAction.PRESS else "release"
        print(f"{event.time_seconds:9.3f}s  {action:<7}  {event.stroke.description}")


def _ask_for_sheet() -> Path:
    answer = input("Drag your sheet music PDF here and press Enter: ").strip().strip('"')
    if not answer:
        raise SheetError("No file was given.")
    return Path(answer)


def _play(arguments: argparse.Namespace) -> None:
    score = _load_sheet(arguments.sheet or _ask_for_sheet())
    _print_summary(score)
    schedule = build_schedule(
        score,
        load_key_map(),
        ScheduleOptions(
            speed=arguments.speed,
            transpose=arguments.transpose,
            humanise_seconds=arguments.humanise / 1000,
        ),
    )
    if schedule.out_of_range_notes:
        print(f"Warning: skipping {len(schedule.out_of_range_notes)} notes outside the 88 keys.")
    if not schedule.events:
        raise SheetError("There are no notes to play.")
    if arguments.dry_run:
        _print_schedule(schedule)
        return

    print(f"Length: {schedule.duration_seconds:.0f} seconds")
    print("F7 start again, F8 close, Page Up/Down transpose")
    clock = SystemClock()
    with WindowsDesktop(allow_any_window=arguments.any_window) as desktop:
        settings = PianoSettings(
            load_button_spots(BUTTON_SPOTS_PATH),
            ButtonMethod[arguments.buttons.upper()],
            LoudnessMode[arguments.loudness.upper()],
            arguments.modifier_gap / 1000,
        )
        build_player(schedule, desktop, desktop, clock, PianoState(), settings, print).run()


def _convert(arguments: argparse.Namespace) -> None:
    score = _load_sheet(arguments.sheet)
    _print_summary(score)
    save_score(score, arguments.output)
    print(f"Saved {arguments.output}")
    if arguments.midi:
        save_midi(score, arguments.midi)
        print(f"Saved {arguments.midi}")


def _show_keys(arguments: argparse.Namespace) -> None:
    score = _load_sheet(arguments.sheet)
    _print_summary(score)
    print("[abc] = press together, <a> = Ctrl+a")
    print(format_text_sheet(score, load_key_map(), arguments.transpose))


def _pick_song(arguments: argparse.Namespace) -> None:
    from roblox_piano.gui.song_picker import open_song_picker

    open_song_picker(arguments.songs, BUTTON_SPOTS_PATH, SheetLoader(CACHE_FOLDER))


def _add_transpose(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--transpose", type=_semitones, default=0, help="shift by semitones")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="roblox-piano",
        description="Play sheet music on a Roblox piano.",
    )
    commands = parser.add_subparsers(required=True)

    pick = commands.add_parser("pick", help="open the song picker window")
    pick.add_argument("--songs", type=Path, default=DEFAULT_SONGS_FOLDER, help="songs folder")
    pick.set_defaults(run=_pick_song)

    play = commands.add_parser("play", help="play a sheet in Roblox")
    play.add_argument("sheet", type=Path, nargs="?", help="a .pdf sheet or converted .json song")
    play.add_argument("--speed", type=_number_between(0.1, 4), default=1.0, help="1 is normal")
    _add_transpose(play)
    play.add_argument(
        "--humanise",
        type=_number_between(0, 100),
        default=DEFAULT_HUMANISE_SECONDS * 1000,
        metavar="MS",
        help="randomly shift each note by up to this many milliseconds",
    )
    play.add_argument(
        "--modifier-gap",
        type=_number_between(0, 100),
        default=DEFAULT_MODIFIER_GAP_SECONDS * 1000,
        metavar="MS",
        help="raise this if black keys play as white keys",
    )
    play.add_argument(
        "--loudness",
        choices=[mode.name.lower() for mode in LoudnessMode],
        default=LoudnessMode.VOLUME.name.lower(),
        help="how to play loud and soft notes",
    )
    play.add_argument(
        "--buttons",
        choices=[method.name.lower() for method in ButtonMethod],
        default=ButtonMethod.MOUSE.name.lower(),
        help="how to press the piano's transpose and volume buttons",
    )
    play.add_argument("--any-window", action="store_true", help="type into any active window")
    play.add_argument("--dry-run", action="store_true", help="print the keys without pressing them")
    play.set_defaults(run=_play)

    convert = commands.add_parser("convert", help="save a sheet as an editable song file")
    convert.add_argument("sheet", type=Path)
    convert.add_argument("-o", "--output", type=Path, required=True, help="song .json to write")
    convert.add_argument("--midi", type=Path, help="also write a .mid file to listen to")
    convert.set_defaults(run=_convert)

    keys = commands.add_parser("keys", help="print the sheet as piano keys")
    keys.add_argument("sheet", type=Path)
    _add_transpose(keys)
    keys.set_defaults(run=_show_keys)
    return parser


def _allow_any_character(stream: object) -> None:
    if isinstance(stream, io.TextIOWrapper):
        stream.reconfigure(errors="replace")


def main(argv: Sequence[str] | None = None) -> int:
    _allow_any_character(sys.stdout)
    _allow_any_character(sys.stderr)
    arguments = build_parser().parse_args(argv)
    try:
        arguments.run(arguments)
    except (SheetError, ButtonSpotsError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("Stopped.")
        return 1
    return 0
