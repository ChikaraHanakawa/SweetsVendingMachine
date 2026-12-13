"""商品を払い出す．

今はハードウェア無しで動かす MockDispenser だけ．
"""
from __future__ import annotations

import logging
import time
from typing import Protocol

logger = logging.getLogger(__name__)


class DispenseError(Exception):
    """払い出しに失敗した（タイムアウト・Arduino からの ERR など）．"""


class Dispenser(Protocol):
    def dispense(self, lane: int) -> None:
        """1 個払い出す．完了するまで戻らない．失敗時は DispenseError. """
        ...


class MockDispenser:
    """ハードウェア無しで動作確認するためのダミー．delay_sec 待ってから成功（または失敗）する．"""

    def __init__(self, delay_sec: float = 2.0, fail: bool = False) -> None:
        self.delay_sec = delay_sec
        self.fail = fail

    def dispense(self, lane: int) -> None:
        logger.info("[Mock] レーン %d を払い出します", lane)
        time.sleep(self.delay_sec)
        if self.fail:
            raise DispenseError("Mock: 失敗するよう設定されています")
