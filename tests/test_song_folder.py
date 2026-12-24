#stellovate

from pathlib import Path

from roblox_piano.library.song_folder import SongFolder


def test_finds_sheets_by_name_and_ignores_other_files(tmp_path: Path) -> None:
    (tmp_path / "anime").mkdir()
    for name in ("b song.pdf", "A Song.json", "anime/hori.PDF", "notes.txt"):
        (tmp_path / name).touch()
    folder = SongFolder(tmp_path)
    assert [song.stem for song in folder.find_songs()] == ["A Song", "b song", "hori"]
    assert [song.stem for song in folder.find_songs(" HORI ")] == ["hori"]


def test_creates_a_missing_folder(tmp_path: Path) -> None:
    assert SongFolder(tmp_path / "songs").find_songs() == ()
    assert (tmp_path / "songs").is_dir()
