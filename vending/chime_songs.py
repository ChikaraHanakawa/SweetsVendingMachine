"""退室チャイムの曲．Notion に貼った YouTube の URL から，最初の 60 秒を wav にして手元に置く．

取得は Notion との同期（別スレッド）で前もって行う．鳴らす時刻にネットワークが切れていても流せる．
"""
from __future__ import annotations

import hashlib
import logging
import random
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from vending.usage import read_rows, write_rows

logger = logging.getLogger(__name__)

SONG_SECONDS = 60
FADE_SECONDS = 3
INDEX = "songs.csv"  # 手元にある曲（ファイル名，曲名）


def song_file(url: str) -> str:
    """URL ごとに決まるファイル名．"""
    return hashlib.sha1(url.encode()).hexdigest()[:12] + ".wav"


def download(url: str, out: Path) -> None:
    """yt-dlp で音声を取り，ffmpeg で最初の 60 秒を wav にする（終わりはフェードアウト，音量はそろえる）．"""
    bin_dir = Path(sys.executable).parent  # yt-dlp と deno は，この仮想環境に入っている
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(
            [sys.executable, "-m", "yt_dlp", "--quiet", "--no-playlist", "--playlist-items", "1",
             "--js-runtimes", f"deno:{bin_dir / 'deno'}",
             "-f", "bestaudio/best", "-o", f"{tmp}/song.%(ext)s", url],
            check=True, capture_output=True, timeout=300,
        )
        source = next(Path(tmp).glob("song.*"))
        wav = Path(tmp) / "out.wav"
        fade = f"afade=t=out:st={SONG_SECONDS - FADE_SECONDS}:d={FADE_SECONDS}"
        subprocess.run(
            ["ffmpeg", "-loglevel", "error", "-i", str(source), "-t", str(SONG_SECONDS),
             "-af", f"loudnorm=I=-16,{fade}", "-ar", "44100", "-ac", "2", str(wav)],
            check=True, capture_output=True, timeout=120,
        )
        shutil.move(wav, out)  # 一時フォルダが別のディスクでも動くように


class ChimeSongs:
    """手元にある曲の一覧．update() は同期のスレッド，pick() は画面側から呼ぶ．"""

    def __init__(self, folder: Path, fetch: Callable[[str, Path], None] = download) -> None:
        self.folder = folder
        self._fetch = fetch
        self._failed: set[str] = set()  # 取れなかった URL．起動し直すまで試さない
        self._songs = {
            row[0]: row[1] for row in read_rows(folder / INDEX)
            if len(row) == 2 and (folder / row[0]).exists()
        }

    def update(self, songs: dict[str, str]) -> None:
        """Notion で「使う」にした曲（URL → 曲名）にそろえる．無い曲は取り，外した曲は消す．"""
        self._failed &= songs.keys()
        self.folder.mkdir(parents=True, exist_ok=True)
        for url, title in songs.items():
            path = self.folder / song_file(url)
            if path.exists() or url in self._failed:
                continue
            try:
                self._fetch(url, path)
                logger.info("退室チャイムの曲を取得しました: %s", title)
            except Exception as e:  # URL の間違い・非公開・通信など
                stderr = (getattr(e, "stderr", b"") or b"").decode(errors="replace").strip()
                logger.warning("退室チャイムの曲を取得できません（%s）: %s", title, stderr[-300:] or e)
                self._failed.add(url)
        keep = {song_file(url): title for url, title in songs.items()
                if (self.folder / song_file(url)).exists()}
        for path in self.folder.glob("*.wav"):
            if path.name not in keep:
                path.unlink()
        write_rows(self.folder / INDEX, [[name, title] for name, title in keep.items()])
        self._songs = keep

    def pick(self) -> tuple[str, Path] | None:
        """ランダムに 1 曲（曲名，ファイル）．曲が無ければ None．"""
        songs = self._songs
        if not songs:
            return None
        name = random.choice(sorted(songs))
        return songs[name], self.folder / name

    def status(self) -> str:
        failed = f"（取得できない曲 {len(self._failed)}）" if self._failed else ""
        return f"{len(self._songs)} 曲{failed}"
