"""全モジュールが import でき，設定のひな形が読める．"""
import importlib

import pytest

from vending.config import PROJECT_ROOT, load_config

MODULES = [
    "vending",
    "vending.__main__",
    "vending.config",
    "vending.nfc_reader",
    "vending.members",
    "vending.usage",
    "vending.inventory",
    "vending.dispenser",
    "vending.sound",
    "vending.chime",
    "vending.controller",
    "vending.flow",
    "vending.notion_sync",
]


@pytest.mark.parametrize("name", MODULES)
def test_import(name: str) -> None:
    importlib.import_module(name)


def test_example_config_loads() -> None:
    config = load_config(PROJECT_ROOT / "config.example.toml")
    assert len(config.lanes) >= 1
    assert config.paths.usage_csv.is_absolute()
