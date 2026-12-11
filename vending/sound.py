"""wav ファイルを再生する．"""
from __future__ import annotations

from pathlib import Path


class Sound:
    def __init__(self, wav_dir: Path) -> None:
        self.wav_dir = wav_dir

    def play(self, name: str) -> None:
        """wav_dir/<name>.wav を再生する．ファイルが無ければ警告だけ出す．"""
        raise NotImplementedError
