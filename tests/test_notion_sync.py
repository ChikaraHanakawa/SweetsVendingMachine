"""Notion 連携のテスト．Notion の代わりに，メモリ上の偽物を使う．"""
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from vending.members import Member
from vending.notion_sync import NotionMemberRepository, NotionSync, NotionUsageStore

NOW = datetime(2026, 12, 16, 15, 0)


class FakeNotion:
    """notion_client.Client のうち，使うメソッドだけを持つ．"""

    def __init__(self) -> None:
        self.members: list[tuple[str, str]] = [("1234567", "山田太郎")]
        self.admins: set[str] | None = None  # None: 「管理者」の列が無い表
        self.usage: list[dict] = []
        self.offline = False
        self.lose_reply = False  # 登録はされるが，返事が届かない
        self.data_sources = SimpleNamespace(query=self._query)
        self.pages = SimpleNamespace(create=self._create)

    def _query(self, data_source_id: str, **kwargs) -> dict:
        if self.offline:
            raise OSError("offline")
        if data_source_id == "M":
            # 1 ページ 1 件で返し，続きの取得も確かめる
            i = int(kwargs.get("start_cursor") or 0)
            more = i + 1 < len(self.members)
            return {
                "object": "list",
                "results": [self._member(*m) for m in self.members[i:i + 1]],
                "has_more": more,
                "next_cursor": str(i + 1) if more else None,
            }
        by_id, by_day = kwargs["filter"]["and"]
        hits = [
            p for p in self.usage
            if p["学籍番号"]["title"][0]["text"]["content"] == by_id["title"]["equals"]
            and p["利用日"]["date"]["start"] == by_day["date"]["equals"]
        ]
        return {"results": hits}

    def _member(self, student_id: str, name: str) -> dict:
        admin = {} if self.admins is None else {
            "管理者": {"type": "checkbox", "checkbox": student_id in self.admins}
        }
        return {"properties": {
            **admin,
            "学籍番号": {"type": "rich_text", "rich_text": [{"plain_text": student_id}]},
            "氏名": {"type": "title", "title": [{"plain_text": name}]},
        }}

    def _create(self, parent: dict, properties: dict) -> None:
        if self.offline:
            raise OSError("offline")
        self.usage.append(properties)
        if self.lose_reply:
            raise OSError("timeout")


def make(tmp_path: Path, notion: FakeNotion) -> NotionSync:
    (tmp_path / "member.csv").write_text("7654321,鈴木花子\n", encoding="utf-8")
    members = NotionMemberRepository(tmp_path / "cache.csv", tmp_path / "member.csv")
    usage = NotionUsageStore(tmp_path / "usage.csv", 0, tmp_path / "pending.csv")
    return NotionSync(notion, "M", "U", members, usage, interval_min=5)


def test_members_are_replaced_and_cached(tmp_path: Path) -> None:
    notion = FakeNotion()
    notion.members.append(("25S0001", "佐藤次郎"))
    sync = make(tmp_path, notion)
    assert sync.members.find("7654321") is not None  # 最初は member.csv
    sync.sync()
    assert sync.members.count() == 2
    assert sync.members.find("7654321") is None
    # 再起動してオフラインでも，前回の内容で照合できる
    notion.offline = True
    again = make(tmp_path, notion)
    again.sync()
    assert again.members.find("25S0001") == Member("25S0001", "佐藤次郎")
    assert "失敗" in again.status()


def test_empty_notion_keeps_members(tmp_path: Path) -> None:
    notion = FakeNotion()
    sync = make(tmp_path, notion)
    sync.sync()
    notion.members = [("", "番号なし")]
    sync.sync()
    assert sync.members.find("1234567") is not None


def test_usage_is_sent_once(tmp_path: Path) -> None:
    notion = FakeNotion()
    sync = make(tmp_path, notion)
    sync.usage.record("1234567", 2, NOW)
    sync.sync()
    sync.sync()
    assert len(notion.usage) == 1
    assert notion.usage[0]["利用日"] == {"date": {"start": "2026-12-16"}}
    assert notion.usage[0]["レーン"] == {"number": 2}
    assert sync.usage.pending() == []


def test_offline_usage_is_sent_later(tmp_path: Path) -> None:
    notion = FakeNotion()
    notion.offline = True
    sync = make(tmp_path, notion)
    sync.usage.record("1234567", 1, NOW)
    sync.sync()
    # 再起動しても，未送信の記録と「今日はもう使った」が残る
    again = make(tmp_path, notion)
    assert again.usage.has_used("1234567", NOW)
    assert len(again.usage.pending()) == 1
    notion.offline = False
    again.sync()
    assert len(notion.usage) == 1
    assert again.usage.pending() == []


def test_lost_reply_does_not_duplicate(tmp_path: Path) -> None:
    notion = FakeNotion()
    notion.lose_reply = True
    sync = make(tmp_path, notion)
    sync.usage.record("1234567", 1, NOW)
    sync.sync()
    assert len(sync.usage.pending()) == 1
    notion.lose_reply = False
    sync.sync()
    assert len(notion.usage) == 1
    assert sync.usage.pending() == []


def test_admin_checkbox(tmp_path: Path) -> None:
    notion = FakeNotion()
    notion.members.append(("25S0001", "佐藤次郎"))
    notion.admins = {"25S0001"}
    sync = make(tmp_path, notion)
    sync.sync()
    assert sync.members.find("25S0001").is_admin
    assert not sync.members.find("1234567").is_admin
    # 再起動してオフラインでも，管理者のまま
    notion.offline = True
    again = make(tmp_path, notion)
    assert again.members.find("25S0001").is_admin
    assert not again.members.find("1234567").is_admin
    # チェックを外すと，次の同期で管理者でなくなる
    notion.offline = False
    notion.admins = set()
    again.sync()
    assert not again.members.find("25S0001").is_admin
