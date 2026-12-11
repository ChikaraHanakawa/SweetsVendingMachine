"""inventory.py のテスト．"""
from pathlib import Path

import pytest

from vending.config import LaneConfig
from vending.inventory import Inventory, OutOfStockError

LANES = [LaneConfig(id=1, name="A", capacity=5), LaneConfig(id=2, name="B", capacity=3)]


def test_starts_full(tmp_path: Path) -> None:
    inv = Inventory(tmp_path / "inv.json", LANES)
    assert inv.get(1) == 5
    assert inv.get(2) == 3


def test_decrement_until_out_of_stock(tmp_path: Path) -> None:
    inv = Inventory(tmp_path / "inv.json", LANES)
    for _ in range(3):
        inv.decrement(2)
    assert inv.get(2) == 0
    with pytest.raises(OutOfStockError):
        inv.decrement(2)
    assert inv.get(2) == 0


def test_survives_restart(tmp_path: Path) -> None:
    path = tmp_path / "inv.json"
    Inventory(path, LANES).decrement(1)
    assert Inventory(path, LANES).get(1) == 4


def test_refill(tmp_path: Path) -> None:
    inv = Inventory(tmp_path / "inv.json", LANES)
    inv.decrement(1)
    inv.decrement(1)
    inv.refill(1)          # 満タン
    assert inv.get(1) == 5
    inv.refill(1, 2)       # 個数指定
    assert inv.get(1) == 2


def test_refill_out_of_range(tmp_path: Path) -> None:
    inv = Inventory(tmp_path / "inv.json", LANES)
    with pytest.raises(ValueError):
        inv.refill(1, 6)
    with pytest.raises(ValueError):
        inv.refill(1, -1)


def test_unknown_lane(tmp_path: Path) -> None:
    inv = Inventory(tmp_path / "inv.json", LANES)
    with pytest.raises(ValueError):
        inv.get(9)
