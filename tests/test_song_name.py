#stellovate

import pytest

from roblox_piano.library.song_name import SongName, parse_song_name


@pytest.mark.parametrize(
    ("stem", "title", "credit"),
    [
        ("I Want to See Hori", "I Want to See Hori", ""),
        ("Franz Liszt - Un Sospiro", "Un Sospiro", "Franz Liszt"),
        (
            "Aaron Monroe_Arranged by DZankis - Class of '09_ The Flip Side",
            "Class of '09: The Flip Side",
            "Aaron Monroe, Arranged by DZankis",
        ),
        ("Carey - All I Want _(Swing version)", "All I Want (Swing version)", "Carey"),
        ("SwZap - “I Want to See Hori”", "I Want to See Hori", "SwZap"),
        ("my_song_name", "my song name", ""),
        ("A - B - C", "C", "A - B"),
        ("Artist - ", "Artist -", ""),
        ("_", "_", ""),
    ],
)
def test_file_names_become_readable(stem: str, title: str, credit: str) -> None:
    assert parse_song_name(stem) == SongName(title, credit)
