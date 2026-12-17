"""chime_songs.py のテスト．YouTube から取る代わりに，偽の取得関数を使う．"""
from pathlib import Path

from vending.chime_songs import ChimeSongs, song_file

A, B, C = "https://youtu.be/a", "https://youtu.be/b", "https://youtu.be/c"


class FakeFetch:
    def __init__(self, broken: tuple[str, ...] = ()) -> None:
        self.broken = broken
        self.calls: list[str] = []

    def __call__(self, url: str, out: Path) -> None:
        self.calls.append(url)
        if url in self.broken:
            raise OSError("Video unavailable")
        out.write_bytes(b"RIFF")


def test_update_downloads_and_removes(tmp_path: Path) -> None:
    fetch = FakeFetch()
    songs = ChimeSongs(tmp_path / "chime", fetch)
    assert songs.pick() is None
    songs.update({A: "曲A", B: "曲B"})
    songs.update({A: "曲A", B: "曲B"})  # 取得済みの曲は取り直さない
    assert fetch.calls == [A, B]
    assert {songs.pick()[0] for _ in range(50)} == {"曲A", "曲B"}  # ランダムに選ぶ
    songs.update({B: "曲B"})  # 「使う」を外した曲は消す
    assert not (tmp_path / "chime" / song_file(A)).exists()
    assert songs.pick() == ("曲B", tmp_path / "chime" / song_file(B))
    songs.update({})
    assert songs.pick() is None
    assert songs.status() == "0 曲"


def test_songs_survive_restart(tmp_path: Path) -> None:
    ChimeSongs(tmp_path, FakeFetch()).update({A: "曲A"})
    again = ChimeSongs(tmp_path, FakeFetch())  # 起動し直してオフラインでも，前の曲を流せる
    assert again.pick() == ("曲A", tmp_path / song_file(A))


def test_broken_url_is_not_retried(tmp_path: Path) -> None:
    fetch = FakeFetch(broken=(C,))
    songs = ChimeSongs(tmp_path, fetch)
    songs.update({A: "曲A", C: "曲C"})
    songs.update({A: "曲A", C: "曲C"})
    assert fetch.calls == [A, C]
    assert songs.status() == "1 曲（取得できない曲 1）"
    assert songs.pick()[0] == "曲A"
    songs.update({A: "曲A"})  # 表から消せば，失敗の数にも入らない
    assert songs.status() == "1 曲"
