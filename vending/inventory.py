"""レーンごとの在庫数を JSON ファイルに保存する．"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from vending.config import LaneConfig

logger = logging.getLogger(__name__)


class OutOfStockError(Exception):
    """在庫 0 のレーンから減らそうとした．"""


class Inventory:
    """在庫数を管理する．ファイルが無い（初回起動）ときは，全レーン満タンとして始める．"""

    def __init__(self, path: Path, lanes: list[LaneConfig]) -> None:
        self.path = path
        self._capacity = {lane.id: lane.capacity for lane in lanes}
        self._stock = dict(self._capacity)
        self._load()

    def get(self, lane: int) -> int:
        self._check_lane(lane)
        return self._stock[lane]

    def decrement(self, lane: int) -> None:
        """在庫を 1 減らす．0 なら OutOfStockError．"""
        self._check_lane(lane)
        if self._stock[lane] <= 0:
            raise OutOfStockError(f"レーン {lane} は在庫がありません")
        self._stock[lane] -= 1
        self._save()

    def refill(self, lane: int, count: int | None = None) -> None:
        """在庫数を count に設定する．省略すると満タン（capacity）にする．"""
        self._check_lane(lane)
        if count is None:
            count = self._capacity[lane]
        if not 0 <= count <= self._capacity[lane]:
            raise ValueError(f"在庫数は 0〜{self._capacity[lane]} で指定してください: {count}")
        self._stock[lane] = count
        self._save()

    def _check_lane(self, lane: int) -> None:
        if lane not in self._capacity:
            raise ValueError(f"存在しないレーンです: {lane}")

    def _load(self) -> None:
        if not self.path.exists():
            logger.info("在庫ファイルが無いので，全レーン満タンで始めます: %s", self.path)
            return
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        for lane in self._capacity:
            # JSON のキーは文字列．設定から消えたレーンは無視，増えたレーンは満タンのまま
            if str(lane) in saved:
                self._stock[lane] = min(int(saved[str(lane)]), self._capacity[lane])
        logger.info("在庫を読み込みました: %s", self._stock)

    def _save(self) -> None:
        # 一時ファイルに書いてから置き換える（書き込み中に電源が落ちても壊れない）
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps({str(k): v for k, v in self._stock.items()}), encoding="utf-8")
        os.replace(tmp, self.path)
