"""商品を払い出す．"""
from __future__ import annotations

from typing import Protocol


class DispenseError(Exception):
    """払い出しに失敗した（タイムアウト・Arduino からの ERR など）．"""


class Dispenser(Protocol):
    def dispense(self, lane: int) -> None:
        """1 個払い出す．完了するまで戻らない．失敗時は DispenseError."""
        ...


class MockDispenser:
    """ハードウェア無しで動作確認するためのダミー．"""

    def __init__(self, delay_sec: float = 2.0, fail: bool = False) -> None:
        self.delay_sec = delay_sec
        self.fail = fail

    def dispense(self, lane: int) -> None:
        raise NotImplementedError
