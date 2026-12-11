"""PasoRi で学生書を読み取り，学籍番号を Signal で通知する."""
from __future__ import annotations

from PySide6.QtCore import QObject, Signal


class NfcWorker(QObject):
    """QThread 上で動かし，カードを読むたびに Signal を出す．"""

    cardRead = Signal(str)   # 学籍番号
    readError = Signal(str)  # エラーの種類

    def run(self) -> None:
        """読み取りループ．stop() が呼ばれるまで戻らない．"""
        raise NotImplementedError

    def stop(self) -> None:
        """読み取りループを止める．"""
        raise NotImplementedError
