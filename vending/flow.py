"""カードをかざしたときの判定（Qt に依存しない）．"""
from __future__ import annotations

from datetime import datetime
from enum import Enum, auto

from vending.inventory import Inventory
from vending.members import Member, MemberRepository
from vending.usage import UsageStore


class CheckResult(Enum):
    OK = auto()            # 受け取れる
    NOT_MEMBER = auto()    # 未登録
    ALREADY_USED = auto()  # 今日はもう受け取った
    SOLD_OUT = auto()      # 全レーン売り切れ


def available_lanes(inventory: Inventory, lane_ids: list[int]) -> list[int]:
    """在庫のあるレーンの番号を返す．"""
    return [lane for lane in lane_ids if inventory.get(lane) > 0]


def check_card(
    student_id: str,
    now: datetime,
    members: MemberRepository,
    usage: UsageStore,
    inventory: Inventory,
    lane_ids: list[int],
) -> tuple[CheckResult, Member | None]:
    """かざされた学籍番号で受け取れるかを判定する．"""
    member = members.find(student_id)
    if member is None:
        return CheckResult.NOT_MEMBER, None
    if usage.has_used(student_id, now):
        return CheckResult.ALREADY_USED, member
    if not available_lanes(inventory, lane_ids):
        return CheckResult.SOLD_OUT, member
    return CheckResult.OK, member
