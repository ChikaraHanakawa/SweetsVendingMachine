"""SerialDispenser のテスト．疑似端末（pty）の向こうにダミーの Arduino を置いて通信する．"""
import os
import pty
import threading
from collections.abc import Callable

import pytest

from vending.dispenser import DispenseError, SerialDispenser


class FakeArduino:
    """1 行受け取るたびに reply(line) の戻り値（行のリスト）を返す．"""

    def __init__(self, reply: Callable[[str], list[str]]) -> None:
        self.master, slave = pty.openpty()
        self.port = os.ttyname(slave)
        self.received: list[str] = []
        self._reply = reply
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        buf = b""
        while True:
            try:
                data = os.read(self.master, 1024)
            except OSError:
                return
            buf += data
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                text = line.decode().strip()
                self.received.append(text)
                for out in self._reply(text):
                    os.write(self.master, (out + "\r\n").encode())


def normal(line: str) -> list[str]:
    if line == "PING":
        return ["PONG"]
    if line.startswith("DISPENSE "):
        lane = line.split()[1]
        return ["# モータ回転中", f"OK {lane}"]  # 途中のデバッグ行は読み捨てられる
    return []


def test_dispense_ok() -> None:
    fake = FakeArduino(normal)
    d = SerialDispenser(fake.port, 115200, timeout_sec=2)
    d.dispense(3)
    assert "DISPENSE 3" in fake.received


def test_dispense_err() -> None:
    def reply(line: str) -> list[str]:
        if line.startswith("DISPENSE"):
            return ["ERR 1 TIMEOUT"]
        return normal(line)

    d = SerialDispenser(FakeArduino(reply).port, 115200, timeout_sec=2)
    with pytest.raises(DispenseError, match="TIMEOUT"):
        d.dispense(1)


def test_dispense_no_reply() -> None:
    def reply(line: str) -> list[str]:
        return [] if line.startswith("DISPENSE") else normal(line)

    d = SerialDispenser(FakeArduino(reply).port, 115200, timeout_sec=0.5)
    with pytest.raises(DispenseError, match="応答がありません"):
        d.dispense(1)


def test_port_missing() -> None:
    d = SerialDispenser("/dev/does-not-exist", 115200, timeout_sec=1)
    with pytest.raises(DispenseError, match="通信できません"):
        d.dispense(1)


def test_ping() -> None:
    d = SerialDispenser(FakeArduino(normal).port, 115200, timeout_sec=1)
    assert d.ping() is True
