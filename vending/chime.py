"""決まった時刻に退室チャイムを鳴らす．"""
from __future__ import annotations

from datetime import date, datetime

from PySide6.QtCore import QObject

from vending.config import ChimeConfig
from vending.sound import Sound


def should_ring(now: datetime, last_rung: date | None, cfg: ChimeConfig) -> bool:
    """今鳴らすべきなら True."""
    raise NotImplementedError


class ChimeScheduler(QObject):
    def __init__(self, cfg: ChimeConfig, sound: Sound) -> None:
        super().__init__()
        self.cfg = cfg
        self.sound = sound

    def start(self) -> None:
        """定期的な時刻チェックを始める."""
        raise NotImplementedError
