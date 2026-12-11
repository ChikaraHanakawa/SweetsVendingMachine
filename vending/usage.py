"""利用記録を SQLite に保存する．"""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path


def business_date(now: datetime, boundary_hour: int) -> date:
    """利用日を返す. boundary_hour 時より前は前日として扱う．"""
    raise NotImplementedError


class UsageStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def has_used(self, student_id: str, day: date) -> bool:
        """その利用日にすでに受け取っていれば True."""
        raise NotImplementedError

    def record(self, student_id: str, lane: int, now: datetime) -> None:
        """払い出し成功後に呼び，利用を記録する．"""
        raise NotImplementedError
