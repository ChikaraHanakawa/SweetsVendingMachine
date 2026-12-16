"""PaSoRi で学生証を読み取り，学籍番号を Signal で通知する．"""
from __future__ import annotations

import logging
import threading
import time

import nfc
import nfc.tag.tt3
from PySide6.QtCore import QObject, Signal

from vending.config import NfcConfig

logger = logging.getLogger(__name__)

# 学生証（FeliCa）の判定条件.
STUDENT_CARD_SYSTEM_CODE = 0x81E1
STUDENT_CARD_PMM = bytes.fromhex("03 32 42 82 82 47 aa ff")
STUDENT_ID_SLICE = slice(2, 9)
RETRY_SEC = 3.0                 # PaSoRi を開けなかったときの再試行間隔


def parse_student_id(block: bytes) -> str | None:
    """ブロック 0 の中身から学籍番号を取り出す．形式が合わなければ None を返す."""
    try:
        text = block.decode("ascii")
    except UnicodeDecodeError:
        return None
    student_id = text[STUDENT_ID_SLICE]
    if len(student_id) != 7 or not student_id.isalnum():
        return None
    return student_id


def read_student_id(tag: nfc.tag.Tag) -> str | None:
    """タグが学生証なら学籍番号を返す．学生証でなければ None．通信失敗時は例外．"""
    if not isinstance(tag, nfc.tag.tt3.Type3Tag):
        return None  # FeliCa ではない
    idm, pmm = tag.polling(system_code=STUDENT_CARD_SYSTEM_CODE)
    if bytes(pmm) != STUDENT_CARD_PMM:
        return None
    tag.idm, tag.pmm, tag.sys = idm, pmm, STUDENT_CARD_SYSTEM_CODE
    sc = nfc.tag.tt3.ServiceCode(128, 0x0B)
    bc = nfc.tag.tt3.BlockCode(0, service=0)
    data = tag.read_without_encryption([sc], [bc])
    return parse_student_id(bytes(data))


class Debouncer:
    """同じキーが window_sec 秒以内に続けて来たら弾く．"""

    def __init__(self, window_sec: float) -> None:
        self.window_sec = window_sec
        self._last: dict[str, float] = {}

    def accept(self, key: str, now: float) -> bool:
        last = self._last.get(key)
        self._last[key] = now
        return last is None or now - last >= self.window_sec


class NfcWorker(QObject):
    """別スレッドで run() を動かし，カードを読むたびに Signal を出す．

    Signal は自動的にメインスレッド（GUI 側）へ届けられる．
    """

    cardRead = Signal(str)   # 学籍番号
    readError = Signal(str)  # "not_student_card" / "read_failed"
    connectedChanged = Signal(bool)  # PaSoRi を使えるか

    def __init__(self, cfg: NfcConfig) -> None:
        super().__init__()
        self.cfg = cfg
        self._stop = threading.Event()
        self._debouncer = Debouncer(cfg.debounce_sec)

    def run(self) -> None:
        """読み取りループ．stop() が呼ばれるまで戻らない．"""
        logger.info("NFC 読み取りを開始します (device=%s)", self.cfg.device)
        while not self._stop.is_set():
            try:
                # PaSoRi は 1 回だけ開き，開いたまま読み続ける
                with nfc.ContactlessFrontend(self.cfg.device) as clf:
                    logger.info("PaSoRi に接続しました: %s", clf)
                    self.connectedChanged.emit(True)
                    self._loop(clf)
            except Exception as e:
                if self._stop.is_set():
                    break
                self.connectedChanged.emit(False)
                logger.warning("PaSoRi を使えません (%s)．%.0f 秒後に再試行します", e, RETRY_SEC)
                self._stop.wait(RETRY_SEC)
        logger.info("NFC 読み取りを停止しました")

    def stop(self) -> None:
        """読み取りループを止める（どのスレッドから呼んでもよい）．"""
        self._stop.set()

    def _loop(self, clf: nfc.ContactlessFrontend) -> None:
        rdwr = {
            "on-connect": self._on_connect,
            "iterations": 1,           # 短い間隔で stop を確認するため
            "interval": 0.1,
            "beep-on-connect": False,
        }
        while not self._stop.is_set():
            result = clf.connect(rdwr=rdwr, terminate=self._stop.is_set)
            if result is False:  # nfcpy は通信エラー時に False を返す
                raise OSError("PaSoRi との通信が切れました")

    def _on_connect(self, tag: nfc.tag.Tag) -> bool:
        try:
            student_id = read_student_id(tag)
        except Exception as e:
            logger.warning("カードの読み取りに失敗しました: %s", e)
            self.readError.emit("read_failed")
            return True

        if student_id is None:
            logger.info("学生証ではないカードです: %s", tag)
            self.readError.emit("not_student_card")
        elif self._debouncer.accept(student_id, time.monotonic()):
            logger.info("学籍番号を読み取りました: %s", student_id)
            self.cardRead.emit(student_id)
        # True を返すと，nfcpy はカードが離れるまで待ってから戻る
        # （かざしたままでも 1 回しか反応しない）
        return True
