"""レーンごとの在庫数を SQLite に保存する. """
from __future__ import annotations

from pathlib import Path


class OutOfStockError(Exception):
    """在庫 0 のレーンから減らそうとした．"""


class Inventory:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def get(self, lane: int) -> int:
        raise NotImplementedError

    def decrement(self, lane: int) -> None:
        """在庫を 1 減らす. 0 なら OutOfStockError."""
        raise NotImplementedError

    def refill(self, lane: int, count: int) -> None:
        """在庫数を count に設定する．"""
        raise NotImplementedError
