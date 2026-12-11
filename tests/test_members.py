"""members.py のテスト．"""
from pathlib import Path

from vending.members import CsvMemberRepository, Member


def write(path: Path, data: bytes) -> Path:
    path.write_bytes(data)
    return path


def test_find_registered(tmp_path: Path) -> None:
    repo = CsvMemberRepository(write(tmp_path / "m.csv", "1234567,山田太郎\n".encode()))
    assert repo.find("1234567") == Member("1234567", "山田太郎")


def test_find_not_registered(tmp_path: Path) -> None:
    repo = CsvMemberRepository(write(tmp_path / "m.csv", "1234567,山田太郎\n".encode()))
    assert repo.find("7654321") is None


def test_bom_crlf_header_and_spaces(tmp_path: Path) -> None:
    # Excel で保存した CSV を想定: BOM 付き・CRLF・ヘッダ行・前後の空白・空行
    data = "﻿学籍番号,氏名\r\n 1234567 , 山田太郎 \r\n\r\n7654321,鈴木花子\r\n".encode()
    repo = CsvMemberRepository(write(tmp_path / "m.csv", data))
    assert repo.find("1234567") == Member("1234567", "山田太郎")
    assert repo.find("7654321") == Member("7654321", "鈴木花子")
    assert repo.find("学籍番号") is None


def test_missing_file_means_nobody_registered(tmp_path: Path) -> None:
    repo = CsvMemberRepository(tmp_path / "nothing.csv")
    assert repo.find("1234567") is None
