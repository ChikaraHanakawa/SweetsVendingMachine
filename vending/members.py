"""学籍番号からメンバーを探す"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class Member:
    student_id: str
    name: str


class MemberRepository(Protocol):
    def find(self, student_id: str) -> Member | None:
        """登録されていれば Member, いなければ None を返す．"""
        ...


class CsvMemberRepository:
    """`学籍番号,氏名` 形式の CSV からメンバーを読む．"""

    def __init__(self, path: Path) -> None:
        self.path = path

    def find(self, student_id: str) -> Member | None:
        raise NotImplementedError