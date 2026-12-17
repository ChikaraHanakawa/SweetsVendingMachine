"""学籍番号からメンバーを探す．

Notion と同期しないときは，CSV（`学籍番号,氏名[,管理者]`）から読む（同期するときは notion_sync.py）．
"""
from __future__ import annotations

import csv
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

logger = logging.getLogger(__name__)

ADMIN_MARK = "管理者"  # CSV の 3 列目がこれなら管理者


@dataclass(frozen=True)
class Member:
    student_id: str
    name: str
    is_admin: bool = False  # かざすと管理画面が出る


class MemberRepository(Protocol):
    def find(self, student_id: str) -> Member | None:
        """登録されていれば Member，いなければ None を返す．"""
        ...

    def count(self) -> int:
        """登録されている人数．"""
        ...


def load_members_csv(path: Path) -> dict[str, Member]:
    """メンバー CSV を読む. """
    members: dict[str, Member] = {}
    # utf-8-sig: Excel が付ける BOM を取り除く / newline="": CRLF を csv モジュールに任せる
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.reader(f):
            if len(row) < 2:
                continue  # 空行など
            student_id, name = row[0].strip(), row[1].strip()
            # 学籍番号は半角英数字．
            if not (student_id.isascii() and student_id.isalnum()):
                continue
            is_admin = len(row) > 2 and row[2].strip() == ADMIN_MARK
            members[student_id] = Member(student_id, name, is_admin)
    return members


class CsvMemberRepository:
    """起動時に CSV を読み込み，以降はメモリ上で照合する．"""

    def __init__(self, path: Path) -> None:
        self.path = path
        try:
            self._members = load_members_csv(path)
            logger.info("メンバーを %d 人読み込みました: %s", len(self._members), path)
        except FileNotFoundError:
            self._members = {}
            logger.warning("メンバー CSV がありません（全員が未登録扱いになります）: %s", path)

    def find(self, student_id: str) -> Member | None:
        return self._members.get(student_id)

    def count(self) -> int:
        return len(self._members)
