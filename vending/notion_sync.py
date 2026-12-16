"""Notion からメンバーを取り込み，利用記録を Notion に送る．

通信はすべて別スレッドで行う．画面側はメモリと手元のファイルだけを見るので，
ネットワークが切れていても動き続ける．
"""
from __future__ import annotations

import csv
import logging
import os
import threading
from datetime import datetime
from pathlib import Path

from notion_client import Client
from notion_client.helpers import collect_paginated_api
from PySide6.QtCore import QObject, Signal

from vending.members import ADMIN_MARK, CsvMemberRepository, Member
from vending.usage import CsvUsageStore, business_date

logger = logging.getLogger(__name__)

# Notion の表の列名（tools/setup_notion.py が作る表と同じ）
MEMBER_NAME, MEMBER_ID, MEMBER_ADMIN = "氏名", "学籍番号", "管理者"
USAGE_ID, USAGE_DAY, USAGE_TIME, USAGE_LANE = "学籍番号", "利用日", "時刻", "レーン"


def plain_text(prop: dict) -> str:
    """タイトル列・テキスト列の中身を文字列にする．"""
    return "".join(part["plain_text"] for part in prop[prop["type"]]).strip()


def write_rows(path: Path, rows: list[list[str]]) -> None:
    """一時ファイルに書いてから置き換える（書き込み中に電源が落ちても壊れない）．"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows(rows)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


class NotionMemberRepository(CsvMemberRepository):
    """前回 Notion から取り込んだ内容（cache）で始め，同期のたびに入れ替える．

    一度も取り込んでいなければ member.csv を使う．
    """

    def __init__(self, cache: Path, member_csv: Path) -> None:
        super().__init__(cache if cache.exists() else member_csv)
        self._cache = cache

    def replace(self, members: dict[str, Member]) -> None:
        write_rows(self._cache, [
            [m.student_id, m.name, ADMIN_MARK if m.is_admin else ""] for m in members.values()
        ])
        self._members = members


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

    def pending(self) -> list[list[str]]:
        """未送信の記録（利用日，時刻，学籍番号，レーン）．"""
        with self._lock:
            return self._read()

    def mark_sent(self, row: list[str]) -> None:
        with self._lock:
            write_rows(self._pending, [r for r in self._read() if r != row])

    def _read(self) -> list[list[str]]:
        if not self._pending.exists():
            return []
        with open(self._pending, encoding="utf-8", newline="") as f:
            return [row for row in csv.reader(f) if len(row) == 4]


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
        members: dict[str, Member] = {}
        for page in pages:
            student_id = plain_text(page["properties"][MEMBER_ID])
            name = plain_text(page["properties"][MEMBER_NAME])
            if not (student_id.isascii() and student_id.isalnum() and name):
                logger.warning("Notion のメンバーの行を飛ばしました: %r %r", student_id, name)
                continue
            # 「管理者」の列が無い表では，全員を管理者でないものとして扱う
            is_admin = page["properties"].get(MEMBER_ADMIN, {}).get("checkbox") is True
            members[student_id] = Member(student_id, name, is_admin)
        if not members:
            # 表を空にした・列を間違えたときに，全員が使えなくなるのを防ぐ
            raise ValueError("Notion のメンバーが 0 人です．前回の内容を使い続けます")
        self.members.replace(members)
        admins = sum(m.is_admin for m in members.values())
        logger.info("Notion からメンバーを %d 人取り込みました（管理者 %d 人）", len(members), admins)

    def _push_usage(self) -> None:
        for row in self.usage.pending():
            day, timestamp, student_id, lane = row
            if not self._already_sent(day, student_id):
                self.client.pages.create(
                    parent={"type": "data_source_id", "data_source_id": self.usage_id},
                    properties={
                        USAGE_ID: {"title": [{"text": {"content": student_id}}]},
                        USAGE_DAY: {"date": {"start": day}},
                        USAGE_TIME: {"date": {"start": timestamp}},
                        USAGE_LANE: {"number": int(lane)},
                    },
                )
                logger.info("Notion に記録しました: %s (利用日 %s)", student_id, day)
            self.usage.mark_sent(row)

    def _already_sent(self, day: str, student_id: str) -> bool:
        """送信後に返事だけ届かなかった場合の二重登録を防ぐ（一人一日一件なので，日と番号で分かる）．"""
        found = self.client.data_sources.query(
            self.usage_id,
            filter={"and": [
                {"property": USAGE_ID, "title": {"equals": student_id}},
                {"property": USAGE_DAY, "date": {"equals": day}},
            ]},
            page_size=1,
        )
        return bool(found["results"])
