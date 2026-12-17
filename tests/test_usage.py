"""usage.py のテスト．"""
from datetime import date, datetime
from pathlib import Path

from vending.usage import CsvUsageStore, business_date


def test_business_date_boundary_0() -> None:
    assert business_date(datetime(2026, 12, 11, 23, 59), 0) == date(2026, 12, 11)
    assert business_date(datetime(2026, 12, 12, 0, 1), 0) == date(2026, 12, 12)


def test_business_date_boundary_4() -> None:
    assert business_date(datetime(2026, 12, 12, 0, 1), 4) == date(2026, 12, 11)
    assert business_date(datetime(2026, 12, 12, 3, 59), 4) == date(2026, 12, 11)
    assert business_date(datetime(2026, 12, 12, 4, 0), 4) == date(2026, 12, 12)


def test_same_day_is_used_next_day_is_not(tmp_path: Path) -> None:
    store = CsvUsageStore(tmp_path / "usage.csv", boundary_hour=0)
    store.record("1234567", lane=1, now=datetime(2026, 12, 11, 15, 0))
    assert store.has_used("1234567", datetime(2026, 12, 11, 20, 0)) is True
    assert store.has_used("1234567", datetime(2026, 12, 12, 9, 0)) is False
    assert store.has_used("7654321", datetime(2026, 12, 11, 20, 0)) is False


def test_late_night_counts_as_previous_day(tmp_path: Path) -> None:
    store = CsvUsageStore(tmp_path / "usage.csv", boundary_hour=4)
    store.record("1234567", lane=1, now=datetime(2026, 12, 11, 23, 59))
    assert store.has_used("1234567", datetime(2026, 12, 12, 0, 1)) is True   # まだ 12/11 扱い
    assert store.has_used("1234567", datetime(2026, 12, 12, 4, 0)) is False  # 12/12 になった


def test_records_survive_restart(tmp_path: Path) -> None:
    path = tmp_path / "usage.csv"
    CsvUsageStore(path, 0).record("1234567", lane=2, now=datetime(2026, 12, 11, 15, 0))
    reopened = CsvUsageStore(path, 0)  # 再起動を想定
    assert reopened.has_used("1234567", datetime(2026, 12, 11, 18, 0)) is True


def test_csv_has_one_header(tmp_path: Path) -> None:
    path = tmp_path / "usage.csv"
    store = CsvUsageStore(path, 0)
    store.record("1234567", lane=1, now=datetime(2026, 12, 11, 15, 0))
    store.record("7654321", lane=2, now=datetime(2026, 12, 11, 16, 0))
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "business_date,timestamp,student_id,lane"
    assert len(lines) == 3


def test_today_and_cancel(tmp_path: Path) -> None:
    path = tmp_path / "usage.csv"
    store = CsvUsageStore(path, 0)
    store.record("1234567", lane=1, now=datetime(2026, 12, 10, 12, 0))  # 前の日
    store.record("1234567", lane=2, now=datetime(2026, 12, 11, 12, 5))
    store.record("7654321", lane=1, now=datetime(2026, 12, 11, 15, 30))
    now = datetime(2026, 12, 11, 18, 0)
    assert store.today(now) == [("15:30", "7654321", 1), ("12:05", "1234567", 2)]
    store.cancel("1234567", now)
    store.cancel("0000000", now)  # 記録の無い人は何もしない
    assert store.today(now) == [("15:30", "7654321", 1)]
    assert not store.has_used("1234567", now)
    # 再起動しても取り消したまま．前の日の記録は残る
    again = CsvUsageStore(path, 0)
    assert again.today(now) == [("15:30", "7654321", 1)]
    assert again.has_used("1234567", datetime(2026, 12, 10, 18, 0))
