"""画面の状態遷移と，認証・払い出しの流れを管理する．"""
from __future__ import annotations

from enum import Enum, auto

from PySide6.QtCore import QObject, Slot

from vending.config import Config
from vending.dispenser import Dispenser
from vending.inventory import Inventory
from vending.members import MemberRepository
from vending.sound import Sound
from vending.usage import UsageStore


class State(Enum):
    IDLE = auto()        # カード待ち
    CHECK = auto()       # 認証中
    SELECT = auto()      # レーン選択
    DISPENSING = auto()  # 払い出し中
    DONE = auto()        # 完了
    MESSAGE = auto()     # 未登録・利用済み・売り切れなどの案内
    ERROR = auto()       # 払い出し失敗など


class Controller(QObject):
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

    @Slot(str)
    def onCardRead(self, student_id: str) -> None:
        raise NotImplementedError

    @Slot(int)
    def selectLane(self, lane: int) -> None:
        raise NotImplementedError

    @Slot()
    def cancel(self) -> None:
        raise NotImplementedError
