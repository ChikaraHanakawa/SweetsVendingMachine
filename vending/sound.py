"""wav ファイルを再生する．"""
from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtMultimedia import QSoundEffect

logger = logging.getLogger(__name__)


class Sound:
    """wav_dir/<name>.wav を鳴らす．再生は待たずにすぐ戻る．"""

    def __init__(self, wav_dir: Path) -> None:
        self.wav_dir = wav_dir
        self._effects: dict[str, QSoundEffect] = {}
        self._song: QSoundEffect | None = None  # 退室チャイムの曲（再生中に消えないよう持っておく）

    def play(self, name: str) -> None:
        """ファイルが無ければ警告だけ出して続行する．"""
        effect = self._effects.get(name)
        if effect is None:
            path = self.wav_dir / f"{name}.wav"
            if not path.exists():
                logger.warning("音声ファイルがありません: %s", path)
                return
            effect = QSoundEffect()
            effect.setSource(QUrl.fromLocalFile(str(path)))
            self._effects[name] = effect  # 2 回目からは読み込み済みのものを使う
        effect.play()

    def play_file(self, path: Path) -> None:
        """wav_dir の外の wav（退室チャイムの曲）を鳴らす．"""
        self.stop()
        self._song = QSoundEffect()
        self._song.setSource(QUrl.fromLocalFile(str(path)))
        self._song.play()

    def stop(self) -> None:
        """鳴っている音を止める．"""
        for effect in [*self._effects.values(), self._song]:
            if effect is not None:
                effect.stop()
