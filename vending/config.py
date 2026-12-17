"""config.toml を読み込み，設定オブジェクト（Config）を返す．"""
from __future__ import annotations

import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

# リポジトリのルート（vending/ の 1 つ上）．相対パスはここを基準にする．
PROJECT_ROOT = Path(__file__).resolve().parents[1]
LOG_PATH = PROJECT_ROOT / "database" / "vending.log"


@dataclass(frozen=True)
class AppConfig:
    fullscreen: bool
    day_boundary_hour: int
    admin_ids: tuple[str, ...] = ()  # 管理者の学籍番号．かざすと管理画面が出る


@dataclass(frozen=True)
class PathsConfig:
    member_csv: Path
    usage_csv: Path
    inventory_json: Path
    wav_dir: Path


@dataclass(frozen=True)
class SerialConfig:
    port: str
    baud: int
    timeout_sec: float
    enabled: bool = False  # true: Arduino で払い出す / false: ダミー（MockDispenser）


@dataclass(frozen=True)
class ChimeConfig:
    time: str  # "HH:MM"
    weekdays_only: bool


@dataclass(frozen=True)
class NfcConfig:
    device: str = "usb"
    debounce_sec: float = 3.0  # 同じカードをこの秒数以内に読んでも無視する


@dataclass(frozen=True)
class NotionConfig:
    enabled: bool = False    # true: メンバーを Notion から取り込み，利用記録を Notion に送る
    interval_min: float = 5  # 同期の間隔（分）


@dataclass(frozen=True)
class LaneConfig:
    id: int
    name: str
    capacity: int


@dataclass(frozen=True)
class Config:
    app: AppConfig
    paths: PathsConfig
    serial: SerialConfig
    chime: ChimeConfig
    nfc: NfcConfig
    notion: NotionConfig
    lanes: list[LaneConfig]


def _to_abs(p: str) -> Path:
    """相対パスなら PROJECT_ROOT 基準の絶対パスにする．"""
    path = Path(p)
    return path if path.is_absolute() else PROJECT_ROOT / path


def load_config(path: Path | None = None) -> Config:
    """設定ファイルを読む. """
    if path is None:
        path = PROJECT_ROOT / "config.toml"
    if not path.exists():
        sys.exit(
            f"[Error] 設定ファイルがありません: {path}\n"
            "config.example.toml を config.toml にコピーしてください．"
        )

    with open(path, "rb") as f:  # tomllib はバイナリモードで開く
        raw = tomllib.load(f)

    app = raw["app"]
    app.pop("dev_mode", None)  # 廃止した項目．古い config.toml に残っていても読めるようにする
    paths = raw["paths"]
    return Config(
        app=AppConfig(**{**app, "admin_ids": tuple(app.get("admin_ids", []))}),
        paths=PathsConfig(
            member_csv=_to_abs(paths["member_csv"]),
            usage_csv=_to_abs(paths.get("usage_csv", "database/usage.csv")),
            inventory_json=_to_abs(paths.get("inventory_json", "database/inventory.json")),
            wav_dir=_to_abs(paths["wav_dir"]),
        ),
        serial=SerialConfig(**raw["serial"]),
        chime=ChimeConfig(**raw["chime"]),
        nfc=NfcConfig(**raw.get("nfc", {})),  # [nfc] が無ければ既定値
        notion=NotionConfig(**raw.get("notion", {})),
        lanes=[LaneConfig(**lane) for lane in raw["lanes"]],
    )
