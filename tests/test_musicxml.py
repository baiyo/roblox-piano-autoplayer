#stellovate

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from roblox_piano.score.musicxml import MusicXmlError, read_musicxml

ATTRIBUTES = (
    "<attributes><divisions>2</divisions>"
    "<time><beats>4</beats><beat-type>4</beat-type></time><staves>2</staves></attributes>"
)


def note(pitch: str, duration: int, extra: str = "", *, chord: bool = False) -> str:
    alter = "<alter>-1</alter>" if "b" in pitch else ""
    return (
        f"<note>{'<chord/>' if chord else ''}"
        f"<pitch><step>{pitch[0]}</step>{alter}<octave>{pitch[-1]}</octave></pitch>"
        f"<duration>{duration}</duration>{extra}</note>"
    )


def measure(content: str, number: int = 1) -> str:
    return f'<measure number="{number}">{content}</measure>'


def document(measures: str) -> str:
    return f'<score-partwise><part id="P1">{measures}</part></score-partwise>'


def write(folder: Path, content: str) -> Path:
    path = folder / "song.musicxml"
    path.write_text(content, encoding="utf-8")
    return path


def onsets(path: Path) -> list[tuple[float, int, float, int]]:
    return [
        (item.start_beat, item.midi_pitch, item.duration_beats, item.staff)
        for item in read_musicxml(path).notes
    ]


def test_reads_chords_staves_and_flats(tmp_path: Path) -> None:
    content = ATTRIBUTES + note("C4", 4) + note("Eb4", 4, chord=True) + note("G4", 4)
    content += "<backup><duration>8</duration></backup><forward><duration>4</duration></forward>"
    content += note("C3", 4, "<staff>2</staff>")
    assert onsets(write(tmp_path, document(measure(content)))) == [
        (0.0, 60, 2.0, 0),
        (0.0, 63, 2.0, 0),
        (2.0, 48, 2.0, 1),
        (2.0, 67, 2.0, 0),
    ]


def test_joins_ties_across_measures(tmp_path: Path) -> None:
    first = measure(ATTRIBUTES + note("C4", 8, '<tie type="start"/>'))
    middle = measure(note("C4", 8, '<tie type="stop"/><tie type="start"/>'), 2)
    last = measure(note("C4", 4, '<tie type="stop"/>') + note("C4", 4), 3)
    path = write(tmp_path, document(first + middle + last))
    assert onsets(path) == [(0.0, 60, 10.0, 0), (10.0, 60, 2.0, 0)]


def grace(pitch: str, attributes: str = "") -> str:
    return (
        f"<note><grace{attributes}/><pitch><step>{pitch[0]}</step><octave>{pitch[-1]}</octave>"
        "</pitch><type>eighth</type></note>"
    )


def test_slashed_grace_note_comes_before_its_main_note(tmp_path: Path) -> None:
    content = ATTRIBUTES + '<sound tempo="75"/>' + note("C4", 4)
    content += grace("D4", ' slash="yes"') + note("E4", 4)
    assert onsets(write(tmp_path, document(measure(content)))) == [
        (0.0, 60, 2.0, 0),
        (pytest.approx(1.9), 62, pytest.approx(0.1), 0),
        (2.0, 64, 2.0, 0),
    ]


def test_grace_note_without_a_slash_takes_half_of_its_main_note(tmp_path: Path) -> None:
    content = ATTRIBUTES + note("C4", 4) + grace("D4") + note("E4", 4)
    assert onsets(write(tmp_path, document(measure(content)))) == [
        (0.0, 60, 2.0, 0),
        (2.0, 62, 1.0, 0),
        (3.0, 64, 1.0, 0),
    ]


def notation(kind: str, content: str) -> str:
    return f"<notations><{kind}>{content}</{kind}></notations>"


@pytest.mark.parametrize(
    ("sign", "pitches"),
    [
        ("<mordent/>", [60, 59, 60]),
        ("<inverted-mordent/>", [60, 62, 60]),
        ("<turn/>", [62, 60, 59, 60]),
        ('<turn slash="yes"/>', [59, 60, 62, 60]),
        ("<inverted-turn/>", [59, 60, 62, 60]),
        ('<turn/><accidental-mark placement="above">flat</accidental-mark>', [61, 60, 59, 60]),
    ],
)
def test_reads_ornaments(sign: str, pitches: list[int], tmp_path: Path) -> None:
    content = ATTRIBUTES + note("C4", 8, notation("ornaments", sign))
    path = write(tmp_path, document(measure(content)))
    assert [item.midi_pitch for item in read_musicxml(path).notes] == pitches


@pytest.mark.parametrize(
    ("signs", "length", "loudness"),
    [
        ("<staccato/>", 2.0, 80),
        ("<staccatissimo/>", 1.0, 80),
        ("<tenuto/>", 4.0, 80),
        ("<staccato/><tenuto/>", 3.0, 80),
        ("<accent/>", 4.0, 96),
        ("<strong-accent/>", 4.0, 104),
    ],
)
def test_reads_articulations(signs: str, length: float, loudness: int, tmp_path: Path) -> None:
    content = ATTRIBUTES + note("C4", 8, notation("articulations", signs))
    played = read_musicxml(write(tmp_path, document(measure(content)))).notes[0]
    assert (played.duration_beats, played.loudness) == (length, loudness)


@pytest.mark.parametrize("sign", ["<trill-mark/>", "<mordent/>", "<tremolo>3</tremolo>"])
@pytest.mark.parametrize("notes_before", [0, 1])
def test_grace_note_with_an_ornament_still_sounds(
    sign: str, notes_before: int, tmp_path: Path
) -> None:
    slashed = grace("D4", ' slash="yes"')
    decorated = slashed.replace("</note>", notation("ornaments", sign) + "</note>")
    content = ATTRIBUTES + note("C4", 4) + slashed * notes_before + decorated + note("C4", 4)
    notes = read_musicxml(write(tmp_path, document(measure(content)))).notes
    assert min(item.duration_beats for item in notes) > 0


def test_reads_flat_keys(tmp_path: Path) -> None:
    key = ATTRIBUTES.replace("<time>", "<key><fifths>-3</fifths></key><time>")
    content = key + note("D4", 8, notation("ornaments", "<inverted-mordent/>"))
    path = write(tmp_path, document(measure(content)))
    assert [item.midi_pitch for item in read_musicxml(path).notes] == [62, 63, 62]


def test_reads_tempo_changes(tmp_path: Path) -> None:
    metronome = (
        "<direction><direction-type><metronome><beat-unit>quarter</beat-unit><beat-unit-dot/>"
        "<per-minute>40</per-minute></metronome></direction-type></direction>"
    )
    content = ATTRIBUTES + metronome + note("C4", 4) + '<sound tempo="47"/>' + note("D4", 4)
    score = read_musicxml(write(tmp_path, document(measure(content))))
    assert [(change.start_beat, change.quarter_bpm) for change in score.tempo_changes] == [
        (0.0, 60.0),
        (2.0, 47.0),
    ]
    assert score.warnings == ()


def test_plays_repeats_with_endings(tmp_path: Path) -> None:
    first = measure(ATTRIBUTES + note("C4", 8))
    ending_one = measure(
        '<barline location="left"><ending number="1" type="start"/></barline>'
        + note("D4", 8)
        + '<barline location="right"><ending number="1" type="stop"/>'
        '<repeat direction="backward"/></barline>',
        2,
    )
    ending_two = measure(
        '<barline location="left"><ending number="2" type="start"/></barline>'
        + note("E4", 8)
        + '<barline location="right"><ending number="2" type="stop"/></barline>',
        3,
    )
    last = measure(note("F4", 8), 4)
    path = write(tmp_path, document(first + ending_one + ending_two + last))
    assert [pitch for _, pitch, _, _ in onsets(path)] == [60, 62, 60, 64, 65]


def test_plays_two_repeated_sections(tmp_path: Path) -> None:
    backward = '<barline><repeat direction="backward"/></barline>'
    forward = '<barline><repeat direction="forward"/></barline>'
    path = write(
        tmp_path,
        document(
            measure(ATTRIBUTES + note("C4", 8) + backward)
            + measure(forward + note("D4", 8) + backward, 2)
            + measure(note("E4", 8), 3)
        ),
    )
    assert [pitch for _, pitch, _, _ in onsets(path)] == [60, 60, 62, 62, 64]


def test_warns_about_a_measure_with_the_wrong_length(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        document(
            measure(ATTRIBUTES + note("C4", 8)) + measure(note("C4", 10), 2) + measure(note("C4", 8), 3)
        ),
    )
    assert any("Measure 2 has 5 beats" in warning for warning in read_musicxml(path).warnings)


def test_reads_compressed_files(tmp_path: Path) -> None:
    path = tmp_path / "song.mxl"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "META-INF/container.xml",
            '<container><rootfiles><rootfile full-path="score.xml"/></rootfiles></container>',
        )
        archive.writestr("score.xml", document(measure(ATTRIBUTES + note("A4", 8))))
    assert onsets(path) == [(0.0, 69, 4.0, 0)]


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16"])
def test_rejects_custom_entities(tmp_path: Path, encoding: str) -> None:
    path = tmp_path / "bomb.musicxml"
    content = '<!DOCTYPE score-partwise [<!ENTITY a "aaaa">]><score-partwise>&a;</score-partwise>'
    path.write_bytes(content.encode(encoding))
    with pytest.raises(MusicXmlError, match="entities"):
        read_musicxml(path)


@pytest.mark.parametrize(
    "content",
    [
        "not xml",
        "<score-timewise/>",
        document(measure(ATTRIBUTES)),
        document(measure(ATTRIBUTES.replace(">2<", ">0<", 1) + note("C4", 1))),
        document(measure(ATTRIBUTES + note("C4", 1).replace(">1<", ">1e999999<"))),
        document(measure(ATTRIBUTES + note("H4", 1))),
    ],
)
def test_rejects_unusable_scores(tmp_path: Path, content: str) -> None:
    with pytest.raises(MusicXmlError):
        read_musicxml(write(tmp_path, content))


def test_accepts_the_standard_doctype(tmp_path: Path) -> None:
    doctype = '<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD" "http://localhost/none.dtd">'
    path = write(tmp_path, doctype + document(measure(ATTRIBUTES + note("C4", 8))))
    assert len(onsets(path)) == 1


def test_reports_a_missing_file(tmp_path: Path) -> None:
    with pytest.raises(MusicXmlError, match="Could not read"):
        read_musicxml(tmp_path / "missing.musicxml")


def direction(content: str, staff: int = 1) -> str:
    return f"<direction>{content}<staff>{staff}</staff></direction>"


def dynamics(name: str, staff: int = 1) -> str:
    content = f"<direction-type><dynamics><{name}/></dynamics></direction-type>"
    return direction(content, staff)


def wedge(kind: str, staff: int = 1) -> str:
    return direction(f'<direction-type><wedge type="{kind}"/></direction-type>', staff)


def test_repeat_starts_at_the_speed_it_had_the_first_time(tmp_path: Path) -> None:
    forward = '<barline><repeat direction="forward"/></barline>'
    backward = '<barline><repeat direction="backward"/></barline>'
    bars = [
        ATTRIBUTES + '<sound tempo="120"/>' + note("C4", 8),
        forward + note("D4", 8),
        '<sound tempo="60"/>' + note("E4", 8) + backward,
    ]
    score = read_musicxml(write(tmp_path, document("".join(map(measure, bars)))))
    assert [(change.start_beat, change.quarter_bpm) for change in score.tempo_changes] == [
        (0, 120),
        (8, 60),
        (12, 120),
        (16, 60),
    ]


def test_plays_a_section_as_often_as_the_repeat_says(tmp_path: Path) -> None:
    repeat = '<barline><repeat direction="backward" times="3"/></barline>'
    path = write(tmp_path, document(measure(ATTRIBUTES + note("C4", 8) + repeat)))
    assert [start for start, _, _, _ in onsets(path)] == [0, 4, 8]


def test_follows_dal_segno_al_coda(tmp_path: Path) -> None:
    bars = [
        ATTRIBUTES + note("C4", 8),
        direction("<direction-type><segno/></direction-type>") + note("D4", 8),
        note("E4", 8) + direction('<sound tocoda="coda"/>'),
        note("F4", 8) + direction('<sound dalsegno="segno"/>'),
        direction('<sound coda="coda"/>') + note("G4", 8),
    ]
    path = write(tmp_path, document("".join(map(measure, bars))))
    assert [pitch for _, pitch, _, _ in onsets(path)] == [60, 62, 64, 65, 62, 64, 67]


def test_da_capo_stops_at_fine(tmp_path: Path) -> None:
    bars = [
        ATTRIBUTES + note("C4", 8) + '<sound fine="yes"/>',
        note("D4", 8) + '<sound dacapo="yes"/>',
    ]
    path = write(tmp_path, document("".join(map(measure, bars))))
    assert [pitch for _, pitch, _, _ in onsets(path)] == [60, 62, 60]


def test_dynamics_and_hairpins_set_the_loudness(tmp_path: Path) -> None:
    first = dynamics("pp") + wedge("crescendo") + note("C4", 4) + note("D4", 4) + wedge("stop")
    path = write(tmp_path, document(measure(ATTRIBUTES + first) + measure(dynamics("ff") + note("E4", 8), 2)))
    assert [item.loudness for item in read_musicxml(path).notes] == [33, 72, 112]


@pytest.mark.parametrize(
    ("lower_mark", "expected"),
    [("", {0: 33, 1: 33}), (dynamics("ff", 2), {0: 33, 1: 112})],
)
def test_a_lone_dynamic_is_for_both_staves(
    tmp_path: Path,
    lower_mark: str,
    expected: dict[int, int],
) -> None:
    content = ATTRIBUTES + dynamics("pp") + lower_mark + note("C4", 8)
    content += "<backup><duration>8</duration></backup>" + note("C3", 8, "<staff>2</staff>")
    notes = read_musicxml(write(tmp_path, document(measure(content)))).notes
    assert {item.staff: item.loudness for item in notes} == expected


def two_staff_bar(before: str = "", after: str = "") -> str:
    lower = "<backup><duration>8</duration></backup>" + note("C3", 8, "<staff>2</staff>")
    return measure(before + note("C5", 8) + after + lower)


def loudness_by_staff(path: Path) -> list[list[int]]:
    notes = read_musicxml(path).notes
    return [[item.loudness for item in notes if item.staff == staff] for staff in (0, 1)]


def test_hairpin_for_both_staves_stops_on_both(tmp_path: Path) -> None:
    bars = [
        two_staff_bar(ATTRIBUTES + dynamics("p") + wedge("crescendo")),
        two_staff_bar(dynamics("sfz", 2), wedge("stop")),
        *[two_staff_bar()] * 3,
        two_staff_bar(wedge("diminuendo"), wedge("stop")),
    ]
    upper, lower = loudness_by_staff(write(tmp_path, document("".join(bars))))
    assert upper[2:] == lower[2:] == [65, 65, 65, 65]


def test_hairpin_on_one_staff_does_not_stop_the_other_one(tmp_path: Path) -> None:
    bars = [
        two_staff_bar(ATTRIBUTES + dynamics("p") + dynamics("p", 2) + wedge("crescendo")),
        two_staff_bar(wedge("crescendo", 2) + dynamics("p")),
        two_staff_bar("", wedge("stop")),
        two_staff_bar("", wedge("stop", 2)),
        two_staff_bar(),
    ]
    _, lower = loudness_by_staff(write(tmp_path, document("".join(bars))))
    assert lower == sorted(lower)
    assert lower[2] < lower[3] < lower[4]


def test_a_jump_marked_no_is_not_followed(tmp_path: Path) -> None:
    bars = ATTRIBUTES + note("C4", 8), '<sound dacapo="no" fine="no"/>' + note("D4", 8)
    path = write(tmp_path, document("".join(map(measure, bars))))
    assert [pitch for _, pitch, _, _ in onsets(path)] == [60, 62]
