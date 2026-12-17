"""chime.py のテスト．"""
from datetime import date, datetime
from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication

from vending.chime import ChimeScheduler, should_ring
from vending.chime_songs import ChimeSongs
from vending.config import ChimeConfig

EVERY_DAY = ChimeConfig(time="21:30", weekdays_only=False)
WEEKDAYS = ChimeConfig(time="21:30", weekdays_only=True)
FRI = date(2026, 12, 11)  # 金曜日
SAT = date(2026, 12, 12)


def at(d: date, hh: int, mm: int) -> datetime:
    return datetime(d.year, d.month, d.day, hh, mm)


def test_before_time() -> None:
    assert should_ring(at(FRI, 21, 29), None, EVERY_DAY) is False


def test_at_and_after_time() -> None:
    assert should_ring(at(FRI, 21, 30), None, EVERY_DAY) is True
    assert should_ring(at(FRI, 23, 0), None, EVERY_DAY) is True


def test_only_once_a_day() -> None:
    assert should_ring(at(FRI, 21, 31), FRI, EVERY_DAY) is False
    assert should_ring(at(SAT, 21, 31), FRI, EVERY_DAY) is True  # 次の日はまた鳴る


def test_weekdays_only() -> None:
    assert should_ring(at(SAT, 21, 30), None, WEEKDAYS) is False
    assert should_ring(at(FRI, 21, 30), None, WEEKDAYS) is True


class FakeSound:
    def __init__(self) -> None:
        self.played: list[str] = []

    def play(self, name: str) -> None:
        self.played.append(name)

    def play_file(self, path: Path) -> None:
        self.played.append(path.name)


@pytest.fixture(scope="module")
def app() -> QCoreApplication:
    return QCoreApplication.instance() or QCoreApplication([])


def test_scheduler_rings_once(app) -> None:
    sound = FakeSound()
    s = ChimeScheduler(EVERY_DAY, sound)
    s.start(now=at(FRI, 20, 0))
    s.check(now=at(FRI, 21, 29))
    s.check(now=at(FRI, 21, 30))
    s.check(now=at(FRI, 21, 31))
    assert sound.played == ["good_children"]


def test_scheduler_started_after_time_does_not_ring(app) -> None:
    sound = FakeSound()
    s = ChimeScheduler(EVERY_DAY, sound)
    s.start(now=at(FRI, 22, 0))
    s.check(now=at(FRI, 22, 1))
    assert sound.played == []
    s.check(now=at(SAT, 21, 30))  # 翌日は鳴る
    assert sound.played == ["good_children"]


def test_scheduler_plays_song_from_notion(app, tmp_path: Path) -> None:
    sound = FakeSound()
    songs = ChimeSongs(tmp_path, lambda url, out: out.write_bytes(b"RIFF"))
    s = ChimeScheduler(EVERY_DAY, sound, songs)
    assert s.ring() == "ずんだもんの声"  # 曲が無いときは，今までどおり
    songs.update({"https://youtu.be/a": "曲A"})
    assert s.ring() == "曲A"
    assert sound.played[0] == "good_children"
    assert sound.played[1].endswith(".wav")
