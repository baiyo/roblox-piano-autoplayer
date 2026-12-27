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


def test_sorts_by_title_and_finds_words_in_any_order(tmp_path: Path) -> None:
    for name in ("Hans Zimmer - Interstellar.pdf", "Zed - Cupid.pdf", "Hori.pdf"):
        (tmp_path / name).touch()
    folder = SongFolder(tmp_path)
    titles = [song.stem for song in folder.find_songs()]
    assert titles == ["Zed - Cupid", "Hori", "Hans Zimmer - Interstellar"]
    assert [song.stem for song in folder.find_songs("inter hans")] == ["Hans Zimmer - Interstellar"]
