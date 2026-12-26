#stellovate

from __future__ import annotations

import pytest

from roblox_piano.playback.key_map import Modifier, load_key_map
from roblox_piano.playback.scheduler import KeyAction, Schedule, ScheduleOptions, build_schedule
from roblox_piano.playback.text_sheet import format_text_sheet
from roblox_piano.score.model import Note, PedalSpan, Score, TempoChange

KEY_MAP = load_key_map()


def make_score(*notes: Note, tempos: tuple[TempoChange, ...] = (TempoChange(0, 60),)) -> Score:
    return Score("Test", notes, tempos)


def times(schedule: Schedule, action: KeyAction) -> list[float]:
    return [event.time_seconds for event in schedule.events if event.action is action]


def test_key_map_covers_all_88_keys_once() -> None:
    assert sorted(KEY_MAP) == list(range(21, 109))
    assert len({(key.physical_key, key.modifier) for key in KEY_MAP.values()}) == 88


@pytest.mark.parametrize(
    ("midi_pitch", "physical_key", "modifier"),
    [
        (21, "1", Modifier.CTRL),
        (35, "t", Modifier.CTRL),
        (36, "1", None),
        (37, "1", Modifier.SHIFT),
        (60, "t", None),
        (61, "t", Modifier.SHIFT),
        (70, "p", Modifier.SHIFT),
        (96, "m", None),
        (97, "y", Modifier.CTRL),
        (108, "j", Modifier.CTRL),
    ],
)
def test_key_map_landmarks(midi_pitch: int, physical_key: str, modifier: Modifier | None) -> None:
    stroke = KEY_MAP[midi_pitch]
    assert (stroke.physical_key, stroke.modifier) == (physical_key, modifier)


def test_tempo_changes_and_speed_set_the_times() -> None:
    score = make_score(
        Note(0, 60, 1),
        Note(4, 62, 1),
        tempos=(TempoChange(0, 60), TempoChange(2, 120)),
    )
    assert times(build_schedule(score, KEY_MAP), KeyAction.PRESS) == [0, 3]
    fast = build_schedule(score, KEY_MAP, ScheduleOptions(speed=2))
    assert times(fast, KeyAction.PRESS) == [0, 1.5]


def test_repeated_note_is_released_before_it_is_struck_again() -> None:
    schedule = build_schedule(make_score(Note(0, 60, 2), Note(1, 60, 1)), KEY_MAP)
    assert times(schedule, KeyAction.PRESS) == [0, 1]
    assert times(schedule, KeyAction.RELEASE) == [0.97, 2]


def test_notes_sharing_a_physical_key_are_both_struck() -> None:
    schedule = build_schedule(make_score(Note(0, 60, 1), Note(0, 61, 1)), KEY_MAP)
    actions = [event.action for event in schedule.events]
    assert actions == [KeyAction.PRESS, KeyAction.RELEASE, KeyAction.PRESS, KeyAction.RELEASE]
    assert [event.midi_pitch for event in schedule.events] == [60, 60, 61, 61]


def test_unison_in_both_hands_is_one_strike_with_the_longest_hold() -> None:
    schedule = build_schedule(make_score(Note(0, 60, 1), Note(0, 60, 3, 1)), KEY_MAP)
    assert times(schedule, KeyAction.PRESS) == [0]
    assert times(schedule, KeyAction.RELEASE) == [3]


def test_transpose_reports_notes_that_leave_the_keyboard() -> None:
    top_note = Note(0, 108, 1)
    schedule = build_schedule(
        make_score(top_note, Note(0, 60, 1)),
        KEY_MAP,
        ScheduleOptions(transpose=1),
    )
    assert schedule.out_of_range_notes == (top_note,)
    assert {event.midi_pitch for event in schedule.events} == {61}


def test_humanise_is_small_and_repeatable() -> None:
    score = make_score(*(Note(beat, 60 + beat, 1) for beat in range(1, 6)))
    options = ScheduleOptions(humanise_seconds=0.02)
    schedule = build_schedule(score, KEY_MAP, options)
    presses = times(schedule, KeyAction.PRESS)
    assert schedule == build_schedule(score, KEY_MAP, options)
    assert presses != [1, 2, 3, 4, 5]
    assert all(abs(press - beat) <= 0.02 for press, beat in zip(presses, range(1, 6)))


def test_text_sheet_groups_chords_and_measures() -> None:
    score = Score("Test", (Note(0, 60, 1), Note(0, 61, 1), Note(4, 21, 1)), (), (0.0, 4.0))
    assert format_text_sheet(score, KEY_MAP) == "[tT]\n<1>"


def test_humanise_keeps_chords_together() -> None:
    score = make_score(Note(2, 60, 1), Note(2, 64, 1), Note(2, 67, 1))
    schedule = build_schedule(score, KEY_MAP, ScheduleOptions(humanise_seconds=0.02))
    assert len(set(times(schedule, KeyAction.PRESS))) == 1


def test_slurred_notes_overlap_and_pedal_holds_notes() -> None:
    score = Score(
        "Test",
        (Note(0, 60, 1, is_slurred=True), Note(1, 62, 1), Note(4, 64, 1)),
        (TempoChange(0, 60),),
        pedal_spans=(PedalSpan(4, 8),),
    )
    releases = times(build_schedule(score, KEY_MAP), KeyAction.RELEASE)
    assert releases == [1.05, 2, 8]


def test_empty_opening_bars_are_skipped_but_a_pickup_is_kept() -> None:
    score = Score(
        "late start",
        (Note(9.0, 60, 1.0), Note(12.0, 62, 1.0)),
        (TempoChange(0.0, 60.0),),
        (0.0, 4.0, 8.0, 12.0),
    )
    schedule = build_schedule(score, load_key_map())
    presses = [event.time_seconds for event in schedule.events if event.action is KeyAction.PRESS]
    assert presses == [1.0, 4.0]


def test_doubled_note_keeps_the_longest_hold_and_the_loudest_strike() -> None:
    score = make_score(Note(0, 60, 2, loudness=33), Note(0, 60, 1, staff=1, loudness=112))
    schedule = build_schedule(score, KEY_MAP)
    assert [(event.time_seconds, event.loudness) for event in schedule.events] == [(0, 112), (2, 112)]
