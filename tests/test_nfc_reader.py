"""nfc_reader のうち，ハードウェア無しで確認できる部分のテスト．"""
from vending.nfc_reader import Debouncer, parse_student_id


def test_parse_student_id_ok() -> None:
    assert parse_student_id(b"001234567xxxxxxx") == "1234567"


def test_parse_student_id_not_ascii() -> None:
    assert parse_student_id(b"\xff\xfe\x00\x00\x00\x00\x00\x00\x00") is None


def test_parse_student_id_too_short() -> None:
    assert parse_student_id(b"0012") is None


def test_debouncer_blocks_same_card_within_window() -> None:
    d = Debouncer(window_sec=3.0)
    assert d.accept("1234567", now=100.0) is True
    assert d.accept("1234567", now=101.0) is False
    assert d.accept("1234567", now=105.0) is True


def test_debouncer_allows_other_card() -> None:
    d = Debouncer(window_sec=3.0)
    assert d.accept("1234567", now=100.0) is True
    assert d.accept("7654321", now=100.5) is True
