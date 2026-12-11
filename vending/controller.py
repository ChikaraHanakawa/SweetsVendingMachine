"""画面の状態遷移と，認証・払い出しの流れを管理する．"""
from __future__ import annotations

import logging
from datetime import datetime
from enum import Enum, auto

from PySide6.QtCore import Property, QObject, Signal, Slot

from vending.config import Config
from vending.dispenser import Dispenser
from vending.inventory import Inventory
from vending.members import MemberRepository
from vending.sound import Sound
from vending.usage import UsageStore

logger = logging.getLogger(__name__)

READ_ERROR_TEXT = {
    "not_student_card": "学生証ではありません",
    "read_failed": "読み取りに失敗しました．もう一度かざしてください",
}


class State(Enum):
    IDLE = auto()        # カード待ち
    CHECK = auto()       # 認証中
    SELECT = auto()      # レーン選択
    DISPENSING = auto()  # 払い出し中
    DONE = auto()        # 完了
    MESSAGE = auto()     # 未登録・利用済み・売り切れなどの案内
    ERROR = auto()       # 払い出し失敗など


class Controller(QObject):
    messageChanged = Signal()

    def __init__(
        self,
        config: Config,
        members: MemberRepository,
        usage: UsageStore,
        inventory: Inventory,
        dispenser: Dispenser,
        sound: Sound,
    ) -> None:
        super().__init__()
        self.config = config
        self.members = members
        self.usage = usage
        self.inventory = inventory
        self.dispenser = dispenser
        self.sound = sound
        self.state = State.IDLE
        self._message = ""

    # ---- QML に公開するプロパティ ----

    def _get_message(self) -> str:
        return self._message

    def _set_message(self, text: str) -> None:
        # 同じ文字列だと画面が変わらないので，時刻を付けて毎回変化させる
        self._message = f"{text}  ({datetime.now():%H:%M:%S})"
        self.messageChanged.emit()

    message = Property(str, _get_message, notify=messageChanged)

    def _get_dev_mode(self) -> bool:
        return self.config.app.dev_mode

    devMode = Property(bool, _get_dev_mode, constant=True)

    # ---- NFC からの通知 ----

    @Slot(str)
    def onCardRead(self, student_id: str) -> None:
        self._set_message(f"学籍番号: {student_id}")

    @Slot(str)
    def onReadError(self, kind: str) -> None:
        self._set_message(READ_ERROR_TEXT.get(kind, kind))

    # ---- QML から呼ぶ操作 ----

    @Slot(str)
    def injectCard(self, student_id: str) -> None:
        """dev_mode 用: 画面から入力した学籍番号を，読み取ったものとして扱う．"""
        student_id = student_id.strip()
        if self.config.app.dev_mode and student_id:
            logger.info("ダミーカード: %s", student_id)
            self.onCardRead(student_id)

    @Slot(int)
    def selectLane(self, lane: int) -> None:
        raise NotImplementedError

    @Slot()
    def cancel(self) -> None:
        raise NotImplementedError
