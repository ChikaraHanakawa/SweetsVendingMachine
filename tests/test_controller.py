"""Controller（状態遷移）のテスト．音声と払い出しはダミーを使う．"""
import dataclasses
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication

from vending.chime import ChimeScheduler
from vending.config import PROJECT_ROOT, LaneConfig, load_config
from vending.controller import Controller
from vending.dispenser import MockDispenser
from vending.inventory import Inventory
from vending.members import CsvMemberRepository
from vending.notion_sync import NotionMemberRepository, Person
from vending.usage import CsvUsageStore

MEMBER = "1234567"


class FakeSound:
    """鳴らした音の名前を記録するだけ．"""

    def __init__(self) -> None:
        self.played: list[str] = []

    def play(self, name: str) -> None:
        self.played.append(name)

    def play_file(self, path: Path) -> None:
        self.played.append(path.name)

    def stop(self) -> None:
        self.played.append("stop")


@pytest.fixture(scope="module")
def app() -> QCoreApplication:
    return QCoreApplication.instance() or QCoreApplication([])


def make(tmp_path: Path, lanes: int = 2, fail: bool = False, delay: float = 0.0) -> Controller:
    config = load_config(PROJECT_ROOT / "config.example.toml")
    config = dataclasses.replace(
        config, lanes=[LaneConfig(id=i, name=f"L{i}", capacity=2) for i in range(1, lanes + 1)]
    )
    (tmp_path / "m.csv").write_text(f"{MEMBER},山田太郎\n", encoding="utf-8")
    c = Controller(
        config,
        members=CsvMemberRepository(tmp_path / "m.csv"),
        usage=CsvUsageStore(tmp_path / "u.csv", 0),
        inventory=Inventory(tmp_path / "i.json", config.lanes),
        dispenser=MockDispenser(delay_sec=delay, fail=fail),
        sound=FakeSound(),
    )
    c.MESSAGE_MS = c.ERROR_MS = c.SELECT_TIMEOUT_MS = 100
    return c


def wait_state(app: QCoreApplication, c: Controller, state: str, timeout: float = 2.0) -> None:
    """Qt のイベントを回しながら，state になるまで待つ．"""
    deadline = time.monotonic() + timeout
    while c.property("state") != state:
        if time.monotonic() > deadline:
            raise AssertionError(f"{state} になりませんでした（今は {c.property('state')}）")
        app.processEvents()
        time.sleep(0.01)


def test_not_member(app, tmp_path: Path) -> None:
    c = make(tmp_path)
    c.onCardRead("7654321")
    assert c.property("state") == "MESSAGE"
    assert c.sound.played == ["not_reg_student"]
    wait_state(app, c, "IDLE")  # 表示時間が過ぎたら待機に戻る


def test_select_and_dispense(app, tmp_path: Path) -> None:
    c = make(tmp_path)
    c.onCardRead(MEMBER)
    assert c.property("state") == "SELECT"
    c.selectLane(2)
    assert c.property("state") == "DISPENSING"
    wait_state(app, c, "DONE")
    assert c.usage.has_used(MEMBER, datetime.now())
    assert c.inventory.get(2) == 1
    assert c.sound.played == ["reg_student", "dispensed"]


def test_already_used(app, tmp_path: Path) -> None:
    c = make(tmp_path)
    c.usage.record(MEMBER, 1, datetime.now())
    c.onCardRead(MEMBER)
    assert c.property("state") == "MESSAGE"
    assert c.sound.played == ["already_used"]


def test_all_sold_out(app, tmp_path: Path) -> None:
    c = make(tmp_path)
    c.inventory.refill(1, 0)
    c.inventory.refill(2, 0)
    c.onCardRead(MEMBER)
    assert c.property("state") == "MESSAGE"
    assert c.sound.played == ["sold_out"]


def test_sold_out_lane_cannot_be_selected(app, tmp_path: Path) -> None:
    c = make(tmp_path)
    c.inventory.refill(1, 0)
    c.onCardRead(MEMBER)
    c.selectLane(1)
    assert c.property("state") == "SELECT"


def test_single_lane_skips_select(app, tmp_path: Path) -> None:
    c = make(tmp_path, lanes=1)
    c.onCardRead(MEMBER)
    assert c.property("state") == "DISPENSING"
    wait_state(app, c, "DONE")
    assert c.inventory.get(1) == 1


def test_failure_is_not_recorded(app, tmp_path: Path) -> None:
    c = make(tmp_path, fail=True)
    c.onCardRead(MEMBER)
    c.selectLane(1)
    wait_state(app, c, "ERROR")
    assert not c.usage.has_used(MEMBER, datetime.now())
    assert c.inventory.get(1) == 2
    # 失敗した人は，もう一度かざせる
    c.onCardRead(MEMBER)
    assert c.property("state") == "SELECT"


def test_cancel(app, tmp_path: Path) -> None:
    c = make(tmp_path)
    c.onCardRead(MEMBER)
    c.cancel()
    assert c.property("state") == "IDLE"


def test_select_timeout(app, tmp_path: Path) -> None:
    c = make(tmp_path)
    c.onCardRead(MEMBER)
    wait_state(app, c, "IDLE")


def test_card_ignored_while_dispensing(app, tmp_path: Path) -> None:
    c = make(tmp_path, delay=0.3)
    c.onCardRead(MEMBER)
    c.selectLane(1)
    c.onCardRead("7654321")
    assert c.property("state") == "DISPENSING"
    wait_state(app, c, "DONE")


ADMIN = "9999999"


def make_admin(tmp_path: Path) -> Controller:
    c = make(tmp_path)
    c.config = dataclasses.replace(
        c.config, app=dataclasses.replace(c.config.app, admin_ids=(ADMIN,))
    )
    return c


def test_admin_card_opens_admin(app, tmp_path: Path) -> None:
    c = make_admin(tmp_path)
    c.onCardRead(ADMIN)
    assert c.property("state") == "ADMIN"


def test_admin_refill_and_adjust(app, tmp_path: Path) -> None:
    c = make_admin(tmp_path)
    c.inventory.refill(1, 0)
    c.onCardRead(ADMIN)
    c.adjustStock(1, 1)
    assert c.inventory.get(1) == 1
    c.adjustStock(1, -5)  # 0 より下にはならない
    assert c.inventory.get(1) == 0
    c.adjustStock(1, 9)   # 容量（2）より上にはならない
    assert c.inventory.get(1) == 2
    c.inventory.refill(1, 0)
    c.refillLane(1)
    assert c.inventory.get(1) == 2
    c.closeAdmin()
    assert c.property("state") == "IDLE"


def test_admin_actions_ignored_outside_admin(app, tmp_path: Path) -> None:
    c = make_admin(tmp_path)
    c.inventory.refill(1, 0)
    c.refillLane(1)
    assert c.inventory.get(1) == 0


def test_admin_play_sound(app, tmp_path: Path) -> None:
    c = make_admin(tmp_path)
    c.playSound("dispensed")      # 管理画面でなければ鳴らない
    assert c.sound.played == []
    c.onCardRead(ADMIN)
    c.playSound("dispensed")
    c.playSound("unknown")        # 一覧に無い名前は無視する
    assert c.sound.played == ["dispensed"]
    assert c.property("state") == "ADMIN"


def test_all_sounds_exist(app, tmp_path: Path) -> None:
    sounds = make(tmp_path).property("sounds")
    assert len(sounds) == 8
    assert all(s["exists"] for s in sounds)


def test_admin_card_check_only(app, tmp_path: Path) -> None:
    c = make_admin(tmp_path)
    c.onCardRead(ADMIN)
    c.onCardRead(MEMBER)
    assert c.property("message") == f"{MEMBER}（山田太郎）: 受け取れます"
    c.onCardRead("7654321")
    assert c.property("message") == "7654321: 未登録です"
    c.onReadError("read_failed")
    assert c.property("message").startswith("読み取りエラー")
    # 画面は管理画面のまま．音も記録も無し
    assert c.property("state") == "ADMIN"
    assert c.sound.played == []
    assert not c.usage.has_used(MEMBER, datetime.now())


def test_admin_info(app, tmp_path: Path) -> None:
    c = make_admin(tmp_path)
    c.usage.record(MEMBER, 1, datetime.now())
    c.onNfcConnected(True)
    info = {row["label"]: row["value"] for row in c.property("adminInfo")}
    assert info["PaSoRi"] == "接続中"
    assert info["メンバー"] == "1 人"
    assert info["今日の利用"] == "1 人"


class FakeNotionSync:
    def __init__(self) -> None:
        self.requests = 0

    def status(self) -> str:
        return "12:34 に同期．未送信 0 件"

    def request(self) -> None:
        self.requests += 1


def make_notion_admin(tmp_path: Path) -> Controller:
    """Notion に山田（カード登録済み）と新人（未登録）がいる状態．"""
    c = make_admin(tmp_path)
    c.notion = FakeNotionSync()
    c.members = NotionMemberRepository(tmp_path / "cache.csv", tmp_path / "cards.csv")
    c.members.replace({"p-1": Person("山田太郎", False), "p-2": Person("新人", False)})
    c.members.register(MEMBER, "p-1", datetime.now())
    return c


def test_register_card(app, tmp_path: Path) -> None:
    c = make_notion_admin(tmp_path)
    c.selectPerson("p-2")  # 管理画面でなければ何もしない
    assert c.property("registerFor") == ""
    c.onCardRead(ADMIN)
    assert c.property("withoutCard") == [{"id": "p-2", "name": "新人"}]
    c.selectPerson("p-2")
    assert c.property("registerFor") == "p-2"
    c.onReadError("read_failed")   # 読み取りに失敗しても，続けてかざせる
    c.onCardRead(MEMBER)           # ほかの人のカードは登録できない
    assert c.members.find(MEMBER).name == "山田太郎"
    assert c.property("registerFor") == "p-2"
    c.onCardRead("26S0001")
    assert c.members.find("26S0001").name == "新人"
    assert c.property("withoutCard") == []
    c.onCardRead("26S0002")        # 登録は 1 枚で終わり，次は判定だけに戻る
    assert c.members.find("26S0002") is None


def test_register_is_cancelled(app, tmp_path: Path) -> None:
    c = make_notion_admin(tmp_path)
    c.onCardRead(ADMIN)
    c.selectPerson("p-2")
    c.refreshAdmin()  # 別のタブを押した
    c.onCardRead("26S0001")
    assert c.members.find("26S0001") is None
    c.selectPerson("p-2")
    c.closeAdmin()
    c.onCardRead(ADMIN)
    c.onCardRead("26S0001")
    assert c.members.find("26S0001") is None


def test_admin_sync_notion(app, tmp_path: Path) -> None:
    c = make_notion_admin(tmp_path)
    c.syncNotion()                # 管理画面でなければ何もしない
    assert c.notion.requests == 0
    c.onCardRead(ADMIN)
    c.syncNotion()
    assert c.notion.requests == 1
    assert c.property("adminInfo")[-1]["value"] == "12:34 に同期．未送信 0 件"


def test_usage_is_sent_to_notion_right_after_dispense(app, tmp_path: Path) -> None:
    c = make(tmp_path)
    c.notion = FakeNotionSync()
    c.onCardRead(MEMBER)
    c.selectLane(1)
    assert c.notion.requests == 0  # まだ受け取っていない
    wait_state(app, c, "DONE")
    assert c.notion.requests == 1


def make_member_admin(tmp_path: Path) -> Controller:
    """MEMBER が，メンバーでもあり管理者でもある．"""
    c = make(tmp_path)
    (tmp_path / "admin.csv").write_text(f"{MEMBER},山田太郎,管理者\n", encoding="utf-8")
    c.members = CsvMemberRepository(tmp_path / "admin.csv")
    return c


def test_member_admin_chooses_admin(app, tmp_path: Path) -> None:
    c = make_member_admin(tmp_path)
    c.onCardRead(MEMBER)
    assert c.property("state") == "CHOOSE"
    c.chooseAdmin()
    assert c.property("state") == "ADMIN"


def test_member_admin_chooses_user(app, tmp_path: Path) -> None:
    c = make_member_admin(tmp_path)
    c.onCardRead(MEMBER)
    c.chooseUser()
    assert c.property("state") == "SELECT"
    c.selectLane(1)
    wait_state(app, c, "DONE")
    assert c.usage.has_used(MEMBER, datetime.now())
    # 2 回目はお菓子を受け取れないが，管理画面は開ける
    c.onCardRead(MEMBER)
    c.chooseUser()
    assert c.property("state") == "MESSAGE"
    c.onCardRead(MEMBER)
    c.chooseAdmin()
    assert c.property("state") == "ADMIN"


def test_choose_cancel_and_timeout(app, tmp_path: Path) -> None:
    c = make_member_admin(tmp_path)
    c.onCardRead(MEMBER)
    c.cancel()
    assert c.property("state") == "IDLE"
    c.chooseAdmin()  # 選択画面でなければ何もしない
    c.chooseUser()
    assert c.property("state") == "IDLE"
    c.onCardRead(MEMBER)
    wait_state(app, c, "IDLE")


def test_today_count(app, tmp_path: Path) -> None:
    c = make(tmp_path)
    assert c.todayCount() == 0
    c.usage.record(MEMBER, 1, datetime.now() - timedelta(days=1))  # 昨日の分は数えない
    assert c.todayCount() == 0
    c.usage.record(MEMBER, 1, datetime.now())
    assert c.todayCount() == 1


def test_old_config_with_dev_mode(tmp_path: Path) -> None:
    text = (PROJECT_ROOT / "config.example.toml").read_text(encoding="utf-8")
    (tmp_path / "c.toml").write_text(text.replace("[app]\n", "[app]\ndev_mode = true\n"), encoding="utf-8")
    assert load_config(tmp_path / "c.toml") == load_config(PROJECT_ROOT / "config.example.toml")


def test_first_card_registers_itself(app, tmp_path: Path) -> None:
    c = make_notion_admin(tmp_path)
    c.onCardRead("26S0001")
    assert c.property("state") == "CHECKING"  # 名前を書いたばかりでも出るように，同期を待つ
    assert c.notion.requests == 1
    c.onSynced()
    assert c.property("state") == "REGISTER"
    assert [p["name"] for p in c.property("withoutCard")] == ["新人"]  # 登録済みの人は選べない
    c.confirmRegister()            # 選ぶ前は何も起きない
    c.selectPerson("p-1")
    assert c.property("registerFor") == ""
    c.selectPerson("p-2")
    c.reselectPerson()
    assert c.property("registerFor") == ""
    c.selectPerson("p-2")
    c.onCardRead("26S0002")        # 途中でほかのカードをかざしても無視する
    assert c.members.find("26S0001") is None  # 「はい」を押すまで登録しない
    c.confirmRegister()
    assert c.members.find("26S0001").name == "新人"
    assert c.property("state") == "SELECT"    # そのままお菓子を選べる
    c.selectLane(1)
    wait_state(app, c, "DONE")
    assert c.usage.has_used("26S0001", datetime.now())


def test_register_cancel_and_timeout(app, tmp_path: Path) -> None:
    c = make_notion_admin(tmp_path)
    c.REGISTER_TIMEOUT_MS = 100
    c.onCardRead("26S0001")
    c.onSynced()
    c.selectPerson("p-2")
    c.cancel()
    assert c.property("state") == "IDLE"
    c.onCardRead("26S0001")
    c.onSynced()
    assert c.property("registerFor") == ""
    wait_state(app, c, "IDLE")
    assert c.members.find("26S0001") is None


def test_unknown_card_when_everyone_is_registered(app, tmp_path: Path) -> None:
    c = make_notion_admin(tmp_path)
    c.members.register("26S0001", "p-2", datetime.now())
    c.onCardRead("26S0002")
    c.onSynced()
    assert c.property("state") == "MESSAGE"
    assert c.sound.played == ["not_reg_student"]


def test_unknown_card_waits_for_sync_until_timeout(app, tmp_path: Path) -> None:
    c = make_notion_admin(tmp_path)
    c.CHECK_TIMEOUT_MS = 100
    c.onCardRead("26S0001")
    c.onSynced()  # CHECKING のとき以外は何もしない
    c.cancel()
    c.onCardRead("26S0001")
    assert c.property("state") == "CHECKING"
    c.onCardRead("26S0002")  # 確認中はほかのカードを無視する
    wait_state(app, c, "REGISTER")  # 同期が終わらなくても，手元のメンバーで続ける


def test_new_name_appears_after_sync(app, tmp_path: Path) -> None:
    c = make_notion_admin(tmp_path)
    c.members.register("26S0001", "p-2", datetime.now())
    c.onCardRead("26S0002")
    # 確認している間に，Notion に書いたばかりの人が取り込まれた
    c.members.replace({**{"p-1": Person("山田太郎", False), "p-2": Person("新人", False)},
                       "p-3": Person("新人2", False)})
    c.onSynced()
    assert c.property("state") == "REGISTER"
    assert [p["name"] for p in c.property("withoutCard")] == ["新人2"]


def test_admins_cannot_be_chosen_by_themselves(app, tmp_path: Path) -> None:
    c = make_notion_admin(tmp_path)
    c.members.replace({**{"p-1": Person("山田太郎", False), "p-2": Person("新人", False)},
                       "p-9": Person("先生", True)})
    c.onCardRead("26S0001")
    c.onSynced()
    assert [p["name"] for p in c.property("withoutCard")] == ["新人"]
    c.selectPerson("p-9")  # 画面に無い人は選べない
    assert c.property("registerFor") == ""
    c.cancel()
    c.onCardRead(ADMIN)  # 管理画面では管理者も並び，代わりに登録できる
    assert [p["name"] for p in c.property("withoutCard")] == ["新人", "先生"]
    c.selectPerson("p-9")
    c.onCardRead("26S0009")
    assert c.members.find("26S0009").is_admin


def test_only_admin_left_is_not_member(app, tmp_path: Path) -> None:
    c = make_notion_admin(tmp_path)
    c.members.replace({"p-1": Person("山田太郎", False), "p-9": Person("先生", True)})
    c.onCardRead("26S0001")
    c.onSynced()
    assert c.property("state") == "MESSAGE"


def test_admin_without_card_is_told(app, tmp_path: Path) -> None:
    c = make_notion_admin(tmp_path)
    c.onCardRead(ADMIN)
    assert "未登録" in c.property("message")
    c = make_admin(tmp_path)  # Notion を使わないときは，いつもの案内
    c.onCardRead(ADMIN)
    assert "未登録" not in c.property("message")


def test_admin_cancels_today_usage(app, tmp_path: Path) -> None:
    c = make_admin(tmp_path)
    c.usage.record(MEMBER, 2, datetime.now())
    c.usage.record("7654321", 1, datetime.now())
    c.cancelUsage(MEMBER)  # 管理画面でなければ何もしない
    assert c.usage.has_used(MEMBER, datetime.now())
    c.onCardRead(ADMIN)
    rows = {r["id"]: (r["name"], r["lane"]) for r in c.property("todayUsage")}
    assert rows == {MEMBER: ("山田太郎", "2. L2"), "7654321": ("未登録（7654321）", "1. L1")}
    c.cancelUsage(MEMBER)
    assert not c.usage.has_used(MEMBER, datetime.now())
    assert [r["id"] for r in c.property("todayUsage")] == ["7654321"]
    assert "山田太郎" in c.property("message")
    c.closeAdmin()
    c.onCardRead(MEMBER)  # もう一度受け取れる
    assert c.property("state") == "SELECT"


def test_nfc_connected(app, tmp_path: Path) -> None:
    c = make(tmp_path)
    assert c.property("nfcConnected") is False
    c.onNfcConnected(True)
    assert c.property("nfcConnected") is True


def test_admin_cancels_registration(app, tmp_path: Path) -> None:
    c = make_notion_admin(tmp_path)
    c.unregisterCard(MEMBER)  # 管理画面でなければ何もしない
    assert c.members.find(MEMBER) is not None
    c.onCardRead(ADMIN)
    assert [r["id"] for r in c.property("registeredCards")] == [MEMBER]
    c.unregisterCard(MEMBER)
    assert c.members.find(MEMBER) is None
    assert c.property("registeredCards") == []


def test_admin_plays_and_stops_chime(app, tmp_path: Path) -> None:
    c = make_admin(tmp_path)
    c.chime = ChimeScheduler(c.config.chime, c.sound)
    c.playChime()  # 管理画面でなければ何もしない
    c.stopSound()
    assert c.sound.played == []
    c.onCardRead(ADMIN)
    c.playChime()
    assert "ずんだもんの声" in c.property("message")
    c.stopSound()
    assert c.sound.played == ["good_children", "stop"]
