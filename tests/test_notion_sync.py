"""Notion 連携のテスト．Notion の代わりに，メモリ上の偽物を使う．"""
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from vending.chime_songs import ChimeSongs
from vending.members import Member
from vending.notion_sync import NotionMemberRepository, NotionSync, NotionUsageStore

NOW = datetime(2026, 12, 16, 15, 0)
YAMADA = "p-1234567"  # 偽物の Notion での，山田太郎の行の ID


class FakeNotion:
    """notion_client.Client のうち，使うメソッドだけを持つ．"""

    def __init__(self) -> None:
        self.members: list[tuple[str, str]] = [("1234567", "山田太郎")]  # （行の ID の後ろ，氏名）
        self.admins: set[str] | None = None  # None: 「管理者」の列が無い表
        self.usage: list[dict] = []
        self.songs: list[tuple[str, str, bool]] = []  # 退室チャイムの曲（曲名，URL，使う）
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
        if data_source_id == "C":
            return {"object": "list", "has_more": False, "next_cursor": None, "results": [
                {"id": f"s-{i}", "properties": {
                    "曲名": {"type": "title", "title": [{"plain_text": title}] if title else []},
                    "URL": {"type": "url", "url": url},
                    "使う": {"type": "checkbox", "checkbox": use},
                }} for i, (title, url, use) in enumerate(self.songs)
            ]}
        by_name, by_day = kwargs["filter"]["and"]
        hits = [
            p for p in self.usage
            if p["氏名"]["title"][0]["text"]["content"] == by_name["title"]["equals"]
            and p["利用日"]["date"]["start"] == by_day["date"]["equals"]
        ]
        return {"results": [{"properties": p} for p in hits]}

    def _member(self, key: str, name: str) -> dict:
        admin = {} if self.admins is None else {
            "管理者": {"type": "checkbox", "checkbox": key in self.admins}
        }
        return {"id": f"p-{key}", "properties": {
            **admin,
            "氏名": {"type": "title", "title": [{"plain_text": name}]},
        }}

    def _create(self, parent: dict, properties: dict) -> None:
        if self.offline:
            raise OSError("offline")
        self.usage.append(properties)
        if self.lose_reply:
            raise OSError("timeout")


def make(tmp_path: Path, notion: FakeNotion) -> NotionSync:
    members = NotionMemberRepository(tmp_path / "cache.csv", tmp_path / "cards.csv")
    usage = NotionUsageStore(tmp_path / "usage.csv", 0, tmp_path / "pending.csv")
    return NotionSync(notion, "M", "U", members, usage, interval_min=5)


def register(sync: NotionSync, *student_ids: str) -> None:
    """学籍番号と同じ名前の行（p-学籍番号）に，カードを登録する．"""
    for student_id in student_ids:
        sync.members.register(student_id, f"p-{student_id}", NOW)


def test_members_are_replaced_and_cached(tmp_path: Path) -> None:
    notion = FakeNotion()
    notion.members.append(("25S0001", "佐藤次郎"))
    sync = make(tmp_path, notion)
    assert sync.members.count() == 0
    register(sync, "25S0001")
    sync.sync()
    assert sync.members.count() == 2
    assert "1234567" not in (tmp_path / "cache.csv").read_text(encoding="utf-8").replace(YAMADA, "")
    # 再起動してオフラインでも，前回の内容で照合できる
    notion.offline = True
    again = make(tmp_path, notion)
    again.sync()
    assert again.members.find("25S0001") == Member("25S0001", "佐藤次郎")
    assert "失敗" in again.status()


def test_empty_notion_keeps_members(tmp_path: Path) -> None:
    notion = FakeNotion()
    sync = make(tmp_path, notion)
    register(sync, "1234567")
    sync.sync()
    notion.members = [("7654321", "")]
    sync.sync()
    assert sync.members.find("1234567") is not None


def test_usage_is_sent_once(tmp_path: Path) -> None:
    notion = FakeNotion()
    sync = make(tmp_path, notion)
    register(sync, "1234567")
    sync.usage.record("1234567", 2, NOW)
    sync.sync()
    sync.sync()
    assert len(notion.usage) == 1
    assert notion.usage[0]["利用日"] == {"date": {"start": "2026-12-16"}}
    assert notion.usage[0]["レーン"] == {"number": 2}
    assert notion.usage[0]["氏名"]["title"][0]["text"]["content"] == "山田太郎"
    assert "1234567" not in str(notion.usage)  # 学籍番号は Notion に送らない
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
    register(sync, "1234567", "25S0001")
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


def test_deleted_member_can_register_again(tmp_path: Path) -> None:
    """間違えて登録したら，Notion の行を消して作り直すと，同じカードを登録し直せる．"""
    notion = FakeNotion()
    sync = make(tmp_path, notion)
    register(sync, "1234567")
    sync.sync()
    notion.members = [("again", "山田太郎")]
    sync.sync()
    assert sync.members.find("1234567") is None
    sync.members.register("1234567", "p-again", NOW)
    assert sync.members.find("1234567").name == "山田太郎"


def test_same_name_on_same_day(tmp_path: Path) -> None:
    notion = FakeNotion()
    notion.members.append(("25S0001", "山田太郎"))
    sync = make(tmp_path, notion)
    register(sync, "1234567", "25S0001")
    sync.usage.record("1234567", 1, NOW)
    sync.usage.record("25S0001", 1, NOW + timedelta(minutes=5))
    sync.sync()
    assert len(notion.usage) == 2


def test_unknown_member_id_is_not_sent(tmp_path: Path) -> None:
    notion = FakeNotion()
    sync = make(tmp_path, notion)
    sync.usage.record("25S0001", 1, NOW)  # 受け取った後，送る前にメンバー表から消えた
    sync.sync()
    assert "25S0001" not in str(notion.usage)
    assert sync.usage.pending() == []


def test_registered_list_and_unregister(tmp_path: Path) -> None:
    notion = FakeNotion()
    notion.members.append(("new", "新人"))
    sync = make(tmp_path, notion)
    sync.sync()
    sync.members.register("1234567", YAMADA, NOW - timedelta(days=1))
    sync.members.register("26S0001", "p-new", NOW)
    again = make(tmp_path, notion)  # 再起動しても，登録した日時が残る
    assert again.members.registered() == [
        ("26S0001", "新人", "2026-12-16 15:00"), ("1234567", "山田太郎", "2026-12-15 15:00")
    ]
    again.members.unregister("26S0001")
    assert make(tmp_path, notion).members.without_card() == [("p-new", "新人")]


def test_old_cards_file_is_readable(tmp_path: Path) -> None:
    (tmp_path / "cache.csv").write_text(f"{YAMADA},山田太郎,\n", encoding="utf-8")
    (tmp_path / "cards.csv").write_text(f"1234567,{YAMADA}\n", encoding="utf-8")  # 日時の列が無い
    assert make(tmp_path, FakeNotion()).members.find("1234567").name == "山田太郎"


def test_cancelled_usage_is_not_sent(tmp_path: Path) -> None:
    notion = FakeNotion()
    notion.offline = True
    sync = make(tmp_path, notion)
    sync.usage.record("1234567", 1, NOW)
    sync.usage.record("7654321", 2, NOW)
    sync.usage.cancel("1234567", NOW)
    assert [row[2] for row in sync.usage.pending()] == ["7654321"]
    assert not sync.usage.has_used("1234567", NOW)


def test_chime_songs_are_pulled(tmp_path: Path) -> None:
    notion = FakeNotion()
    notion.songs = [
        ("曲A", "https://youtu.be/a", True),
        ("", "https://youtu.be/b", True),     # 曲名が空なら URL を名前にする
        ("曲C", "https://youtu.be/c", False),  # 「使う」にチェックが無い
        ("曲D", None, True),                   # URL が空
    ]
    fetched: list[str] = []
    songs = ChimeSongs(tmp_path / "chime", lambda url, out: (fetched.append(url), out.write_bytes(b"")))
    sync = make(tmp_path, notion)
    sync.chime_id, sync.songs = "C", songs
    sync.sync()
    assert fetched == ["https://youtu.be/a", "https://youtu.be/b"]
    assert {songs.pick()[0] for _ in range(50)} == {"曲A", "https://youtu.be/b"}
    assert "失敗" not in sync.status()


def test_chime_songs_are_optional(tmp_path: Path) -> None:
    sync = make(tmp_path, FakeNotion())  # NOTION_CHIME_ID が無い
    sync.sync()
    assert "失敗" not in sync.status()
