"""flow.py（カードの判定）のテスト．"""
from datetime import datetime
from pathlib import Path

from vending.config import LaneConfig
from vending.flow import CheckResult, available_lanes, check_card
from vending.inventory import Inventory
from vending.members import CsvMemberRepository
from vending.usage import CsvUsageStore

NOW = datetime(2026, 12, 11, 15, 0)
LANES = [LaneConfig(id=1, name="A", capacity=2), LaneConfig(id=2, name="B", capacity=2)]


def setup(tmp_path: Path):
    (tmp_path / "m.csv").write_text("1234567,山田太郎\n", encoding="utf-8")
    members = CsvMemberRepository(tmp_path / "m.csv")
    usage = CsvUsageStore(tmp_path / "u.csv", 0)
    inventory = Inventory(tmp_path / "i.json", LANES)
    return members, usage, inventory


def test_ok(tmp_path: Path) -> None:
    members, usage, inv = setup(tmp_path)
    result, member = check_card("1234567", NOW, members, usage, inv, [1, 2])
    assert result is CheckResult.OK
    assert member is not None and member.name == "山田太郎"


def test_not_member(tmp_path: Path) -> None:
    members, usage, inv = setup(tmp_path)
    assert check_card("7654321", NOW, members, usage, inv, [1, 2])[0] is CheckResult.NOT_MEMBER


def test_already_used(tmp_path: Path) -> None:
    members, usage, inv = setup(tmp_path)
    usage.record("1234567", 1, NOW)
    assert check_card("1234567", NOW, members, usage, inv, [1, 2])[0] is CheckResult.ALREADY_USED


def test_sold_out(tmp_path: Path) -> None:
    members, usage, inv = setup(tmp_path)
    inv.refill(1, 0)
    inv.refill(2, 0)
    assert check_card("1234567", NOW, members, usage, inv, [1, 2])[0] is CheckResult.SOLD_OUT


def test_available_lanes(tmp_path: Path) -> None:
    _, _, inv = setup(tmp_path)
    inv.refill(1, 0)
    assert available_lanes(inv, [1, 2]) == [2]
