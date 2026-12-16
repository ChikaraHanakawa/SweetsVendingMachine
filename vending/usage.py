"""利用記録（一人一日一個の判定）．

今は CSV に記録する．Notion は後で
"""
from __future__ import annotations

import csv
import logging
import os
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Protocol

logger = logging.getLogger(__name__)

CSV_FIELDS = ["business_date", "timestamp", "student_id", "lane"]


def business_date(now: datetime, boundary_hour: int) -> date:
    """利用日を返す．boundary_hour 時より前は前日として扱う．

    例: boundary_hour=4 なら，12/12 の 3:59 は 12/11 の利用になる．
    """
    return (now - timedelta(hours=boundary_hour)).date()


class UsageStore(Protocol):
    def has_used(self, student_id: str, now: datetime) -> bool:
        """now の利用日に，すでに受け取っていれば True．"""
        ...

    def record(self, student_id: str, lane: int, now: datetime) -> None:
        """払い出し成功後に呼び，利用を記録する．"""
        ...

    def count(self, now: datetime) -> int:
        """now の利用日に受け取った人数．"""
        ...


class CsvUsageStore:
    """利用記録を CSV に追記する．判定はメモリ上の集合で行う．

    起動時に CSV を読み直すので，再起動してもその日の記録は残る．
    """

    def __init__(self, path: Path, boundary_hour: int) -> None:
        self.path = path
        self.boundary_hour = boundary_hour
        self._used: set[tuple[date, str]] = set()  # (利用日, 学籍番号)
        self._load()

    def has_used(self, student_id: str, now: datetime) -> bool:
        return (business_date(now, self.boundary_hour), student_id) in self._used

    def record(self, student_id: str, lane: int, now: datetime) -> None:
        day = business_date(now, self.boundary_hour)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        is_new = not self.path.exists()
        with open(self.path, "a", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            if is_new:
                writer.writerow(CSV_FIELDS)
            writer.writerow([day.isoformat(), now.isoformat(timespec="seconds"), student_id, lane])
            f.flush()
            os.fsync(f.fileno())  # 直後に電源が落ちても残るように
        self._used.add((day, student_id))
        logger.info("利用を記録しました: %s (利用日 %s, レーン %d)", student_id, day, lane)

    def count(self, now: datetime) -> int:
        today = business_date(now, self.boundary_hour)
        return sum(day == today for day, _ in self._used)

    def _load(self) -> None:
        if not self.path.exists():
            return
        with open(self.path, encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                try:
                    day = date.fromisoformat(row["business_date"])
                    self._used.add((day, row["student_id"]))
                except (KeyError, TypeError, ValueError):
                    logger.warning("利用記録の壊れた行を飛ばしました: %s", row)
        logger.info("利用記録を %d 件読み込みました: %s", len(self._used), self.path)
