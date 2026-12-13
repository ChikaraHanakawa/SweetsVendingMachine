"""商品を払い出す．

- MockDispenser: ハードウェア無しで動作確認するためのダミー
- SerialDispenser: USB シリアルで Arduino に払い出しを頼む
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Protocol

import serial

logger = logging.getLogger(__name__)

HANDSHAKE_SEC = 5.0  # 接続直後に PONG を待つ時間（Uno R3 は接続時に再起動するため長め）


class DispenseError(Exception):
    """払い出しに失敗した（タイムアウト・Arduino からの ERR など）．"""


class Dispenser(Protocol):
    def dispense(self, lane: int) -> None:
        """1 個払い出す．完了するまで戻らない．失敗時は DispenseError．"""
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


class SerialDispenser:
    """Arduino に払い出しを頼む．

    ポートは最初の払い出しのときに開く．USB が抜けたら閉じ，次の払い出しで開き直す．
    """

    def __init__(self, port: str, baud: int, timeout_sec: float) -> None:
        self.port = port
        self.baud = baud
        self.timeout_sec = timeout_sec
        self._ser: serial.Serial | None = None
        self._lock = threading.Lock()  # 同時に 2 つのコマンドを送らない

    def dispense(self, lane: int) -> None:
        with self._lock:
            try:
                ser = self._ensure_open()
                ser.reset_input_buffer()
                self._send(ser, f"DISPENSE {lane}")
                reply = self._wait_for(ser, (f"OK {lane}", f"ERR {lane}"), self.timeout_sec)
            except (serial.SerialException, OSError) as e:
                self._close()
                raise DispenseError(f"Arduino と通信できません: {e}") from e
            if reply is None:
                raise DispenseError(f"Arduino から {self.timeout_sec} 秒以内に応答がありません")
            if reply.startswith("ERR"):
                raise DispenseError(f"Arduino がエラーを返しました: {reply}")
            logger.info("払い出し完了 (レーン %d)", lane)

    def ping(self) -> bool:
        """Arduino が応答するかを確かめる（管理画面・動作確認用）．"""
        with self._lock:
            try:
                ser = self._ensure_open()
                self._send(ser, "PING")
                return self._wait_for(ser, ("PONG",), 2.0) is not None
            except (serial.SerialException, OSError) as e:
                logger.warning("PING 失敗: %s", e)
                self._close()
                return False

    def close(self) -> None:
        with self._lock:
            self._close()

    # ---- 内部 ----

    def _ensure_open(self) -> serial.Serial:
        if self._ser is not None:
            return self._ser
        logger.info("Arduino に接続します: %s", self.port)
        ser = serial.Serial(self.port, self.baud, timeout=0.1)
        # 接続直後は再起動中のことがあるので，PONG が返るまで PING を送り続ける
        deadline = time.monotonic() + HANDSHAKE_SEC
        while time.monotonic() < deadline:
            self._send(ser, "PING")
            if self._wait_for(ser, ("PONG",), 0.5) is not None:
                self._ser = ser
                logger.info("Arduino に接続しました")
                return ser
        ser.close()
        raise serial.SerialException(f"{HANDSHAKE_SEC} 秒以内に Arduino が応答しません（PONG なし）")

    def _close(self) -> None:
        if self._ser is not None:
            try:
                self._ser.close()
            except Exception:
                pass
            self._ser = None

    @staticmethod
    def _send(ser: serial.Serial, line: str) -> None:
        ser.write((line + "\n").encode("ascii"))
        ser.flush()

    @staticmethod
    def _wait_for(ser: serial.Serial, prefixes: tuple[str, ...], timeout: float) -> str | None:
        """prefixes のどれかで始まる行が来たら返す．それ以外の行（READY・デバッグ表示）は読み捨てる．"""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            raw = ser.readline()
            if not raw:
                continue
            line = raw.decode("ascii", errors="replace").strip()
            if line.startswith(prefixes):
                return line
            if line:
                logger.debug("Arduino: %s", line)
        return None
