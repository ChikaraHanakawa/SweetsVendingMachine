"""chime.py のテスト．"""
from datetime import date, datetime

import pytest
from PySide6.QtCore import QCoreApplication

from vending.chime import ChimeScheduler, should_ring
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
