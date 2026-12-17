"""Notion からメンバーを取り込み，利用記録を Notion に送る．

通信はすべて別スレッドで行う．画面側はメモリと手元のファイルだけを見るので，
ネットワークが切れていても動き続ける．
"""
from __future__ import annotations

import csv
import logging
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from notion_client import Client
from notion_client.helpers import collect_paginated_api
from PySide6.QtCore import QObject, Signal

from vending.members import ADMIN_MARK, Member
from vending.usage import CsvUsageStore, business_date, write_rows

logger = logging.getLogger(__name__)

# Notion の表の列名（tools/setup_notion.py が作る表と同じ）
MEMBER_NAME, MEMBER_ADMIN = "氏名", "管理者"
USAGE_NAME, USAGE_DAY, USAGE_TIME, USAGE_LANE = "氏名", "利用日", "時刻", "レーン"
OLD_MEMBER_ID = "学籍番号"  # 以前の表にあった列．残っていれば手元に引き継ぐ（列は消してよい）


def plain_text(prop: dict) -> str:
    """タイトル列・テキスト列の中身を文字列にする．"""
    return "".join(part["plain_text"] for part in prop[prop["type"]]).strip()


def read_rows(path: Path) -> list[list[str]]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.reader(f))


@dataclass(frozen=True)
class Person:
    """Notion のメンバー表の 1 行．学籍番号は Notion に置かないので，ここには無い．"""

    name: str
    is_admin: bool


@dataclass(frozen=True)
class Card:
    """登録された学生証．"""

    page_id: str        # Notion の行の ID
    registered_at: str  # 登録した日時（Notion の表から引き継いだ分は空）


class NotionMemberRepository:
    """Notion のメンバーと，手元の「学籍番号 → Notion の行」の対応（cards）を組み合わせて照合する．

    メンバーは前回取り込んだ内容（cache）で始め，同期のたびに入れ替える．
    """

    def __init__(self, cache: Path, cards: Path) -> None:
        self._cache = cache
        self._cards_path = cards
        self._lock = threading.Lock()  # 登録（画面側）と引き継ぎ（別スレッド）が同時に触るため
        # 行の ID には必ず "-" が入る（学籍番号で保存していた以前の形式の行は読み飛ばす）
        self._people = {
            row[0]: Person(row[1], row[2] == ADMIN_MARK)
            for row in read_rows(cache) if len(row) == 3 and "-" in row[0]
        }
        # 日時の列が無い以前の形式も読む
        self._cards = {
            row[0]: Card(row[1], row[2] if len(row) == 3 else "")
            for row in read_rows(cards) if len(row) in (2, 3)
        }

    def find(self, student_id: str) -> Member | None:
        card = self._cards.get(student_id)
        person = self._people.get(card.page_id) if card else None
        return Member(student_id, person.name, person.is_admin) if person else None

    def count(self) -> int:
        return len(self._people)

    def without_card(self, admins: bool = True) -> list[tuple[str, str]]:
        """カードが未登録の人（行の ID，氏名）．admins=False なら管理者を除く．"""
        registered = {card.page_id for card in self._cards.values()}
        return [
            (page_id, p.name) for page_id, p in self._people.items()
            if page_id not in registered and (admins or not p.is_admin)
        ]

    def registered(self) -> list[tuple[str, str, str]]:
        """カードを登録した人（学籍番号，氏名，登録した日時）．新しい順．"""
        rows = [
            (student_id, self._people[card.page_id].name, card.registered_at)
            for student_id, card in self._cards.items() if card.page_id in self._people
        ]
        return sorted(rows, key=lambda row: row[2], reverse=True)

    def register(self, student_id: str, page_id: str, now: datetime) -> None:
        """学生証を，Notion のメンバーに結び付ける．"""
        with self._lock:
            card = Card(page_id, now.isoformat(sep=" ", timespec="minutes"))
            self._save_cards({**self._cards, student_id: card})

    def unregister(self, student_id: str) -> None:
        """登録を取り消す．その人は「カードが未登録」に戻る．"""
        with self._lock:
            self._save_cards({k: card for k, card in self._cards.items() if k != student_id})

    def replace(self, people: dict[str, Person]) -> None:
        write_rows(self._cache, [
            [page_id, p.name, ADMIN_MARK if p.is_admin else ""] for page_id, p in people.items()
        ])
        self._people = people

    def import_cards(self, cards: dict[str, str]) -> None:
        """Notion の「学籍番号」列に残っている番号を，手元に引き継ぐ（登録済みのものは変えない）．"""
        with self._lock:
            registered = {card.page_id for card in self._cards.values()}
            new = {
                student_id: Card(page_id, "") for student_id, page_id in cards.items()
                if self.find(student_id) is None and page_id not in registered
            }
            if new:
                self._save_cards({**self._cards, **new})
                logger.info("学籍番号を %d 人分，Notion から手元に引き継ぎました", len(new))

    def _save_cards(self, cards: dict[str, Card]) -> None:
        write_rows(self._cards_path, [[k, c.page_id, c.registered_at] for k, c in cards.items()])
        self._cards = cards


class NotionUsageStore(CsvUsageStore):
    """CSV に記録したうえで，Notion への未送信リスト（pending）にも加える．

    判定は CSV の記録だけで行うので，Notion に繋がらなくても一人一日一個が守られる．
    """

    def __init__(self, path: Path, boundary_hour: int, pending: Path) -> None:
        super().__init__(path, boundary_hour)
        self._pending = pending
        self._lock = threading.Lock()  # 記録（画面側）と送信（別スレッド）が同時に触るため

    def record(self, student_id: str, lane: int, now: datetime) -> None:
        super().record(student_id, lane, now)
        day = business_date(now, self.boundary_hour).isoformat()
        with self._lock:
            row = [day, now.astimezone().isoformat(timespec="seconds"), student_id, str(lane)]
            write_rows(self._pending, [*self._read(), row])

    def cancel(self, student_id: str, now: datetime) -> None:
        """まだ送っていなければ，送らないようにする（送った分は Notion に残る）．"""
        super().cancel(student_id, now)
        day = business_date(now, self.boundary_hour).isoformat()
        with self._lock:
            write_rows(self._pending, [r for r in self._read() if r[0] != day or r[2] != student_id])

    def pending(self) -> list[list[str]]:
        """未送信の記録（利用日，時刻，学籍番号，レーン）．"""
        with self._lock:
            return self._read()

    def mark_sent(self, row: list[str]) -> None:
        with self._lock:
            write_rows(self._pending, [r for r in self._read() if r != row])

    def _read(self) -> list[list[str]]:
        return [row for row in read_rows(self._pending) if len(row) == 4]


class NotionSync(QObject):
    """別スレッドで run() を動かし，起動時・一定間隔・request() のたびに同期する．"""

    synced = Signal()  # 同期が終わった（失敗も含む）

    def __init__(
        self,
        client: Client,
        members_id: str,
        usage_id: str,
        members: NotionMemberRepository,
        usage: NotionUsageStore,
        interval_min: float,
    ) -> None:
        super().__init__()
        self.client = client
        self.members_id = members_id
        self.usage_id = usage_id
        self.members = members
        self.usage = usage
        self.interval_sec = interval_min * 60
        self._result = "まだ同期していません"
        self._wake = threading.Event()
        self._stop = threading.Event()

    def run(self) -> None:
        while not self._stop.is_set():
            self._wake.clear()
            self.sync()
            self._wake.wait(self.interval_sec)

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()

    def request(self) -> None:
        """次の時刻を待たずに，すぐ同期する．"""
        self._wake.set()

    def status(self) -> str:
        return f"{self._result}．未送信 {len(self.usage.pending())} 件"

    def sync(self) -> None:
        now = datetime.now().strftime("%H:%M")
        errors = []
        # 片方が失敗しても，もう片方は行う
        for label, job in (("メンバー", self._pull_members), ("記録", self._push_usage)):
            try:
                job()
            except Exception as e:  # 通信・権限・列名の間違いなど．次の同期でやり直す
                logger.warning("Notion との同期に失敗しました（%s）: %s", label, e)
                errors.append(label)
        self._result = f"{now} に失敗（{'・'.join(errors)}）" if errors else f"{now} に同期"
        self.synced.emit()

    def _pull_members(self) -> None:
        pages = collect_paginated_api(self.client.data_sources.query, data_source_id=self.members_id)
        people: dict[str, Person] = {}
        old_ids: dict[str, str] = {}
        for page in pages:
            props = page["properties"]
            name = plain_text(props[MEMBER_NAME])
            if not name:
                logger.warning("Notion のメンバーの，氏名が空の行を飛ばしました")
                continue
            # 「管理者」の列が無い表では，全員を管理者でないものとして扱う
            people[page["id"]] = Person(name, props.get(MEMBER_ADMIN, {}).get("checkbox") is True)
            student_id = plain_text(props[OLD_MEMBER_ID]) if OLD_MEMBER_ID in props else ""
            if student_id.isascii() and student_id.isalnum():
                old_ids[student_id] = page["id"]
        if not people:
            # 表を空にした・列を間違えたときに，全員が使えなくなるのを防ぐ
            raise ValueError("Notion のメンバーが 0 人です．前回の内容を使い続けます")
        self.members.replace(people)
        self.members.import_cards(old_ids)
        admins = sum(p.is_admin for p in people.values())
        logger.info(
            "Notion からメンバーを %d 人取り込みました（管理者 %d 人，カード未登録 %d 人）",
            len(people), admins, len(self.members.without_card()),
        )

    def _push_usage(self) -> None:
        for row in self.usage.pending():
            day, timestamp, student_id, lane = row
            member = self.members.find(student_id)
            name = member.name if member else "不明"  # 学籍番号は Notion に送らない
            if not self._already_sent(day, timestamp, name):
                self.client.pages.create(
                    parent={"type": "data_source_id", "data_source_id": self.usage_id},
                    properties={
                        USAGE_NAME: {"title": [{"text": {"content": name}}]},
                        USAGE_DAY: {"date": {"start": day}},
                        USAGE_TIME: {"date": {"start": timestamp}},
                        USAGE_LANE: {"number": int(lane)},
                    },
                )
                logger.info("Notion に記録しました: %s (利用日 %s)", student_id, day)
            self.usage.mark_sent(row)

    def _already_sent(self, day: str, timestamp: str, name: str) -> bool:
        """送信後に返事だけ届かなかった場合の二重登録を防ぐ．

        同じ日に同姓同名の人が使うこともあるので，時刻まで比べる（Notion 側の丸めを見込んで 1 分未満の差）．
        """
        found = self.client.data_sources.query(
            self.usage_id,
            filter={"and": [
                {"property": USAGE_NAME, "title": {"equals": name}},
                {"property": USAGE_DAY, "date": {"equals": day}},
            ]},
        )
        sent_at = datetime.fromisoformat(timestamp)
        times = [page["properties"][USAGE_TIME]["date"] for page in found["results"]]
        return any(
            t and abs((datetime.fromisoformat(t["start"]) - sent_at).total_seconds()) < 60 for t in times
        )
