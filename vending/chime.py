"""決まった時刻に退室チャイムを鳴らす．"""
from __future__ import annotations

import logging
from datetime import date, datetime, time

from PySide6.QtCore import QObject, QTimer

from vending.chime_songs import ChimeSongs
from vending.config import ChimeConfig
from vending.sound import Sound

logger = logging.getLogger(__name__)

CHECK_INTERVAL_MS = 30_000     # 30 秒ごとに時刻を確認する
CHIME_SOUND = "good_children"  # database/wav/good_children.wav（曲が無いときに鳴らす）


def parse_hhmm(text: str) -> time:
    """"21:30" → time(21, 30)"""
    hour, minute = text.split(":")
    return time(int(hour), int(minute))


def should_ring(now: datetime, last_rung: date | None, cfg: ChimeConfig) -> bool:
    """今鳴らすべきなら True．

    「ちょうど 21:30」ではなく「21:30 を過ぎていて，今日まだ鳴らしていない」で判定する．
    """
    if cfg.weekdays_only and now.weekday() >= 5:  # 5=土, 6=日
        return False
    if last_rung == now.date():
        return False
    return now.time() >= parse_hhmm(cfg.time)


class ChimeScheduler(QObject):
    def __init__(self, cfg: ChimeConfig, sound: Sound, songs: ChimeSongs | None = None) -> None:
        super().__init__()
        self.cfg = cfg
        self.sound = sound
        self.songs = songs
        self.last_rung: date | None = None
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.check)

    def start(self, now: datetime | None = None) -> None:
        """定期的な時刻チェックを始める．"""
        now = now or datetime.now()
        # 起動したのがチャイムの時刻より後なら，その日は鳴らさない（起動直後に鳴るのを防ぐ）
        if now.time() >= parse_hhmm(self.cfg.time):
            self.last_rung = now.date()
        self._timer.start(CHECK_INTERVAL_MS)
        logger.info("退室チャイム: 毎日 %s（平日のみ: %s）", self.cfg.time, self.cfg.weekdays_only)

    def check(self, now: datetime | None = None) -> None:
        now = now or datetime.now()
        if should_ring(now, self.last_rung, self.cfg):
            self.last_rung = now.date()
            self.ring()

    def ring(self) -> str:
        """Notion の曲からランダムに 1 曲流す．曲が無ければずんだもんの声．流したものの名前を返す．"""
        song = self.songs.pick() if self.songs is not None else None
        if song is None:
            logger.info("退室チャイムを鳴らします")
            self.sound.play(CHIME_SOUND)
            return "ずんだもんの声"
        title, path = song
        logger.info("退室チャイムを鳴らします: %s", title)
        self.sound.play_file(path)
        return title
