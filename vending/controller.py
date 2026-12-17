"""画面の状態遷移と，認証・払い出しの流れを管理する．"""
from __future__ import annotations

import logging
import socket
import threading
from datetime import datetime
from enum import Enum

from PySide6.QtCore import Property, QCoreApplication, QObject, QTimer, Signal, Slot

from vending.chime import ChimeScheduler
from vending.config import LOG_PATH, Config
from vending.dispenser import DispenseError, Dispenser
from vending.flow import CheckResult, available_lanes, check_card
from vending.inventory import Inventory, OutOfStockError
from vending.members import MemberRepository
from vending.notion_sync import NotionSync
from vending.sound import Sound
from vending.usage import UsageStore

logger = logging.getLogger(__name__)


class State(Enum):
    IDLE = "IDLE"              # カード待ち
    CHOOSE = "CHOOSE"          # 管理者が，お菓子か管理画面かを選ぶ
    CHECKING = "CHECKING"      # 初めてのカード．Notion と同期して，名前の一覧を最新にする
    REGISTER = "REGISTER"      # 初めてのカード．自分の名前を選んで登録する
    SELECT = "SELECT"          # レーン選択
    DISPENSING = "DISPENSING"  # 払い出し中
    DONE = "DONE"              # 完了
    MESSAGE = "MESSAGE"        # 未登録・利用済み・売り切れ・読み取りエラーの案内
    ERROR = "ERROR"            # 払い出し失敗
    ADMIN = "ADMIN"            # 管理画面


# 判定結果ごとの（画面の文言，音声ファイル名）
CHECK_FEEDBACK = {
    CheckResult.NOT_MEMBER: ("登録されていないのだ", "not_reg_student"),
    CheckResult.ALREADY_USED: ("今日はもう受け取ったのだ．また明日！", "already_used"),
    CheckResult.SOLD_OUT: ("ぜんぶ売り切れなのだ…", "sold_out"),
}

READ_ERROR_TEXT = {
    "not_student_card": "学生証ではないのだ",
    "read_failed": "読み取りに失敗したのだ．もう一度かざしてね",
}

LOG_LINES = 12  # 管理画面の「ログ」に出す行数

# 管理画面でかざしたときに出す判定
CHECK_LABELS = {
    CheckResult.OK: "受け取れます",
    CheckResult.NOT_MEMBER: "未登録です",
    CheckResult.ALREADY_USED: "今日は受け取り済みです",
    CheckResult.SOLD_OUT: "全レーン売り切れです",
}

# 管理画面の「音声」に並べる（音声ファイル名，鳴る場面）
SOUND_LABELS = {
    "reg_student": "認証 OK",
    "not_reg_student": "未登録",
    "error_student": "読み取りエラー",
    "already_used": "利用済み",
    "sold_out": "売り切れ",
    "dispensed": "払い出し完了",
    "dispense_error": "払い出し失敗",
    "good_children": "退室チャイム",
}

# カードを受け付ける状態（案内を表示している間も，次の人がかざせる）
ACCEPT_CARD_STATES = (State.IDLE, State.MESSAGE, State.DONE, State.ERROR)


def local_ip() -> str:
    """この機械の IP アドレス（ssh 用）．実際には何も送信しない．"""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
            return s.getsockname()[0]
        except OSError:
            return "ネットワーク未接続"


class Controller(QObject):
    stateChanged = Signal()
    messageChanged = Signal()
    lanesChanged = Signal()
    adminInfoChanged = Signal()
    dispenseFinished = Signal(int, str)  # (レーン, エラー文．成功なら空文字)

    # 表示時間（ミリ秒）．テストでは短くする
    MESSAGE_MS = 3000
    ERROR_MS = 6000
    SELECT_TIMEOUT_MS = 30000
    REGISTER_TIMEOUT_MS = 60000
    CHECK_TIMEOUT_MS = 8000  # 同期がこれより長くかかったら，手元のメンバーで続ける
    ADMIN_TIMEOUT_MS = 120000

    def __init__(
        self,
        config: Config,
        members: MemberRepository,
        usage: UsageStore,
        inventory: Inventory,
        dispenser: Dispenser,
        sound: Sound,
        notion: NotionSync | None = None,
        chime: ChimeScheduler | None = None,
    ) -> None:
        super().__init__()
        self.config = config
        self.members = members
        self.usage = usage
        self.inventory = inventory
        self.dispenser = dispenser
        self.sound = sound
        self.notion = notion
        self.chime = chime

        self._state = State.IDLE
        self._message = ""
        self._nfc_connected = False
        self._student_id: str | None = None  # 認証済みで，まだ受け取っていない人
        self._register_for = ""  # カードを登録する相手として選んだ人（Notion の行の ID）

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._on_timeout)
        # 払い出しスレッドからの完了通知は，この Signal でメインスレッドに戻す
        self.dispenseFinished.connect(self._on_dispense_finished)

    # ---- QML に公開するプロパティ ----

    def _get_state(self) -> str:
        return self._state.value

    state = Property(str, _get_state, notify=stateChanged)

    def _get_message(self) -> str:
        return self._message

    message = Property(str, _get_message, notify=messageChanged)

    def _get_lanes(self) -> list[dict]:
        return [
            {
                "id": lane.id,
                "name": lane.name,
                "stock": self.inventory.get(lane.id),
                "capacity": lane.capacity,
                "soldOut": self.inventory.get(lane.id) == 0,
            }
            for lane in self.config.lanes
        ]

    lanes = Property("QVariantList", _get_lanes, notify=lanesChanged)

    def _get_sounds(self) -> list[dict]:
        wav_dir = self.config.paths.wav_dir
        return [
            {"name": name, "label": label, "exists": (wav_dir / f"{name}.wav").exists()}
            for name, label in SOUND_LABELS.items()
        ]

    sounds = Property("QVariantList", _get_sounds, constant=True)

    def _get_admin_info(self) -> list[dict]:
        """管理画面の「状態」に出す（項目，値）の一覧．"""
        cfg = self.config
        serial = f"Arduino ({cfg.serial.port})" if cfg.serial.enabled else "ダミー"
        chime = cfg.chime.time + ("（平日のみ）" if cfg.chime.weekdays_only else "")
        if self.chime is not None and self.chime.songs is not None:
            chime += f"．Notion の曲 {self.chime.songs.status()}"
        members = f"{self.members.count()} 人"
        if self.notion is not None:
            members += f"（カード未登録 {len(self._without_card())} 人）"
        rows = [
            ("PaSoRi", "接続中" if self._nfc_connected else "未接続"),
            ("払い出し", serial),
            ("メンバー", members),
            ("今日の利用", f"{self.usage.count(datetime.now())} 人"),
            ("退室チャイム", chime),
            ("IP アドレス", local_ip()),
        ]
        if self.notion is not None:
            rows.append(("Notion", self.notion.status()))
        return [{"label": label, "value": value} for label, value in rows]

    adminInfo = Property("QVariantList", _get_admin_info, notify=adminInfoChanged)

    def _get_notion_enabled(self) -> bool:
        return self.notion is not None

    notionEnabled = Property(bool, _get_notion_enabled, constant=True)

    def _get_without_card(self) -> list[dict]:
        """カードが未登録の人（管理画面の「カード」と，初めてのカードの登録画面に並べる）．"""
        if self.notion is None:
            return []
        return [{"id": page_id, "name": name} for page_id, name in self._without_card().items()]

    withoutCard = Property("QVariantList", _get_without_card, notify=adminInfoChanged)

    def _get_registered_cards(self) -> list[dict]:
        """管理画面の「カード」に並べる，登録済みの人．"""
        if self.notion is None:
            return []
        return [
            {"id": student_id, "name": name, "at": at or "（引き継ぎ）"}
            for student_id, name, at in self.members.registered()
        ]

    registeredCards = Property("QVariantList", _get_registered_cards, notify=adminInfoChanged)

    def _get_today_usage(self) -> list[dict]:
        """管理画面の「利用」に並べる，今日受け取った人．新しい順．"""
        lane_names = {lane.id: f"{lane.id}. {lane.name}" for lane in self.config.lanes}
        rows = []
        for at, student_id, lane in self.usage.today(datetime.now()):
            member = self.members.find(student_id)
            name = member.name if member else f"未登録（{student_id}）"
            rows.append({"id": student_id, "name": name, "at": at, "lane": lane_names.get(lane, str(lane))})
        return rows

    todayUsage = Property("QVariantList", _get_today_usage, notify=adminInfoChanged)

    def _get_nfc_connected(self) -> bool:
        return self._nfc_connected

    nfcConnected = Property(bool, _get_nfc_connected, notify=adminInfoChanged)

    def _get_register_for(self) -> str:
        return self._register_for

    registerFor = Property(str, _get_register_for, notify=adminInfoChanged)

    def _get_recent_log(self) -> str:
        try:
            lines = LOG_PATH.read_text(encoding="utf-8", errors="replace").splitlines()
        except FileNotFoundError:
            return "ログがありません"
        return "\n".join(lines[-LOG_LINES:])

    recentLog = Property(str, _get_recent_log, notify=adminInfoChanged)

    # ---- NFC からの通知 ----

    @Slot(str)
    def onCardRead(self, student_id: str) -> None:
        if self._state is State.ADMIN:
            if self._register_for:
                self._register_card(student_id)
            else:
                self._admin_check_card(student_id)
            return
        if self._state not in ACCEPT_CARD_STATES:
            logger.info("%s 中なのでカードを無視します: %s", self._state.value, student_id)
            return

        if self._is_admin(student_id):
            logger.info("管理者のカード: %s", student_id)
            member = self.members.find(student_id)
            if member is None:  # メンバーではないので，お菓子は受け取れない
                self._open_admin(
                    "この学生証は未登録です（「カード」で自分の名前に登録できます）" if self.notion is not None else ""
                )
            else:
                self._student_id = student_id
                self._go(State.CHOOSE, f"{member.name} さん", self.SELECT_TIMEOUT_MS)
            return

        self._start_user(student_id)

    def _open_admin(self, text: str = "") -> None:
        self._student_id = None
        self._register_for = ""
        self.lanesChanged.emit()
        self._go(State.ADMIN, text or "カードをかざすと，判定だけを確認できます", self.ADMIN_TIMEOUT_MS)

    def _start_user(self, student_id: str) -> None:
        """受け取れるかを判定し，受け取れるならレーンの選択に進む．"""
        result, member = check_card(
            student_id, datetime.now(), self.members, self.usage, self.inventory, self._lane_ids()
        )
        logger.info("判定: %s → %s", student_id, result.name)
        if result is CheckResult.NOT_MEMBER and self.notion is not None:
            # 名前を書いたばかりの人も一覧に出るように，同期が終わるのを待つ（onSynced）
            self._student_id = student_id
            self.notion.request()
            self._go(State.CHECKING, "名前の一覧を確認しているのだ…", self.CHECK_TIMEOUT_MS)
            return
        if result is not CheckResult.OK:
            text, sound = CHECK_FEEDBACK[result]
            self.sound.play(sound)
            self._go(State.MESSAGE, text, self.MESSAGE_MS)
            return

        assert member is not None
        self._student_id = student_id
        self.sound.play("reg_student")
        if len(self.config.lanes) == 1:
            self._start_dispense(self.config.lanes[0].id)
        else:
            self.lanesChanged.emit()  # 最新の在庫で選択画面を出す
            self._go(State.SELECT, f"{member.name} さん，どれにする？", self.SELECT_TIMEOUT_MS)

    @Slot()
    def onSynced(self) -> None:
        """Notion との同期が終わった（失敗も含む）．"""
        if self._state is State.CHECKING:
            self._finish_check()

    def _finish_check(self) -> None:
        """名前を選べる人がいれば登録へ．いなければ未登録と伝える．"""
        if self._without_card():
            self._start_register()
            return
        self._student_id = None
        text, sound = CHECK_FEEDBACK[CheckResult.NOT_MEMBER]
        self.sound.play(sound)
        self._go(State.MESSAGE, text, self.MESSAGE_MS)

    def _start_register(self) -> None:
        """初めてのカード．カードが未登録の人の中から，自分の名前を選んでもらう．"""
        self._register_for = ""
        self.adminInfoChanged.emit()
        self._go(State.REGISTER, "あなたの名前を選んでください", self.REGISTER_TIMEOUT_MS)

    @Slot(str)
    def onReadError(self, kind: str) -> None:
        if self._state is State.ADMIN:
            self._admin_changed(f"読み取りエラー: {READ_ERROR_TEXT.get(kind, kind)}", self._register_for)
            return
        if self._state not in ACCEPT_CARD_STATES:
            return
        self.sound.play("error_student")
        self._go(State.MESSAGE, READ_ERROR_TEXT.get(kind, kind), self.MESSAGE_MS)

    @Slot(bool)
    def onNfcConnected(self, connected: bool) -> None:
        if connected != self._nfc_connected:
            self._nfc_connected = connected
            self.adminInfoChanged.emit()

    # ---- QML から呼ぶ操作 ----

    @Slot(result=int)
    def todayCount(self) -> int:
        """今日受け取った人数（待機画面に出す）．"""
        return self.usage.count(datetime.now())

    @Slot(int)
    def selectLane(self, lane: int) -> None:
        if self._state is not State.SELECT:
            return
        if lane not in available_lanes(self.inventory, self._lane_ids()):
            logger.info("売り切れのレーンは選べません: %d", lane)
            return
        self._start_dispense(lane)

    @Slot()
    def chooseAdmin(self) -> None:
        """管理者が「管理画面を開く」を選んだ．"""
        if self._state is State.CHOOSE:
            self._open_admin()

    @Slot()
    def chooseUser(self) -> None:
        """管理者が「お菓子を受け取る」を選んだ．以降はほかの利用者と同じ．"""
        if self._state is State.CHOOSE:
            self._start_user(self._student_id)

    @Slot()
    def confirmRegister(self) -> None:
        """登録の確認で「はい」を押した．登録して，そのままお菓子の選択に進む．"""
        if self._state is not State.REGISTER or not self._register_for:
            return
        student_id, page_id = self._student_id, self._register_for
        name = self._without_card().get(page_id)
        if name is None:  # 選んだ後に，Notion から消えた
            self._start_register()
            return
        self.members.register(student_id, page_id, datetime.now())
        logger.info("本人がカードを登録しました: %s → %s", student_id, name)
        self._register_for = ""
        self.adminInfoChanged.emit()
        self._start_user(student_id)

    @Slot()
    def reselectPerson(self) -> None:
        """登録の確認で「選び直す」を押した．"""
        if self._state is State.REGISTER:
            self._start_register()

    @Slot()
    def cancel(self) -> None:
        if self._state in (State.SELECT, State.CHOOSE, State.REGISTER):
            logger.info("選択をやめました")
            self._back_to_idle()

    # ---- 管理画面の操作 ----

    @Slot(int)
    def refillLane(self, lane: int) -> None:
        """満タンにする．"""
        if self._state is State.ADMIN:
            self.inventory.refill(lane)
            self._admin_changed(f"レーン {lane} を満タンにしました")

    @Slot(int, int)
    def adjustStock(self, lane: int, delta: int) -> None:
        """在庫数を delta だけ増減する（0〜容量の範囲に収める）．"""
        if self._state is not State.ADMIN:
            return
        capacity = next(x.capacity for x in self.config.lanes if x.id == lane)
        count = min(max(self.inventory.get(lane) + delta, 0), capacity)
        self.inventory.refill(lane, count)
        self._admin_changed(f"レーン {lane} の在庫を {count} にしました")

    @Slot()
    def refreshAdmin(self) -> None:
        """「状態」「ログ」を最新にする．"""
        if self._state is State.ADMIN:
            if self._register_for:
                self._admin_changed("カードの登録をやめました")
            self._timer.start(self.ADMIN_TIMEOUT_MS)  # 操作したので放置タイマーを延ばす
            self.adminInfoChanged.emit()

    @Slot()
    def syncNotion(self) -> None:
        """Notion と今すぐ同期する．終わると「状態」の表示が変わる．"""
        if self._state is State.ADMIN and self.notion is not None:
            self.notion.request()
            self._admin_changed("Notion との同期を始めました")

    @Slot(str)
    def selectPerson(self, page_id: str) -> None:
        """カードを登録する人を選ぶ．管理画面では，次にかざしたカードがその人のものになる．"""
        name = self._without_card().get(page_id) if self.notion is not None else None
        if not name:
            return
        if self._state is State.ADMIN:
            self._admin_changed(f"{name} さんの学生証をかざしてください", page_id)
        elif self._state is State.REGISTER:
            self._register_for = page_id
            self.adminInfoChanged.emit()
            self._go(State.REGISTER, f"{name} さんで登録します．よろしいですか？", self.REGISTER_TIMEOUT_MS)

    @Slot(str)
    def unregisterCard(self, student_id: str) -> None:
        """管理画面で，カードの登録を取り消す．"""
        member = self.members.find(student_id)
        if self._state is State.ADMIN and self.notion is not None and member is not None:
            self.members.unregister(student_id)
            self._admin_changed(f"{member.name} さんの登録（{student_id}）を取り消しました")

    @Slot(str)
    def cancelUsage(self, student_id: str) -> None:
        """管理画面で，今日の受け取りを取り消す（その人はもう一度受け取れる．在庫は戻さない）．"""
        if self._state is not State.ADMIN:
            return
        member = self.members.find(student_id)
        self.usage.cancel(student_id, datetime.now())
        note = "．Notion に送った記録は Notion で消してください" if self.notion is not None else ""
        self._admin_changed(f"{member.name if member else student_id} さんの今日の受け取りを取り消しました{note}")

    @Slot(str)
    def playSound(self, name: str) -> None:
        """音声を試しに鳴らす．"""
        if self._state is State.ADMIN and name in SOUND_LABELS:
            self.sound.play(name)
            self._admin_changed(f"再生: {SOUND_LABELS[name]}（{name}.wav）")

    @Slot()
    def playChime(self) -> None:
        """退室チャイムを試しに鳴らす（曲があればランダムに 1 曲）．"""
        if self._state is State.ADMIN and self.chime is not None:
            self._admin_changed(f"再生: 退室チャイム（{self.chime.ring()}）")

    @Slot()
    def stopSound(self) -> None:
        if self._state is State.ADMIN:
            self.sound.stop()
            self._admin_changed("音を止めました")

    @Slot()
    def closeAdmin(self) -> None:
        if self._state is State.ADMIN:
            self._back_to_idle()

    @Slot()
    def quitApp(self) -> None:
        """アプリを終了する（メンテナンス用）．"""
        if self._state is State.ADMIN:
            logger.info("管理画面からアプリを終了します")
            QCoreApplication.quit()

    def _admin_check_card(self, student_id: str) -> None:
        """判定の結果だけを表示する．払い出しも記録もしない．"""
        result, member = check_card(
            student_id, datetime.now(), self.members, self.usage, self.inventory, self._lane_ids()
        )
        name = f"（{member.name}）" if member else ""
        admin = "．管理者のカードです" if self._is_admin(student_id) else ""
        self._admin_changed(f"{student_id}{name}: {CHECK_LABELS[result]}{admin}")

    def _register_card(self, student_id: str) -> None:
        """選んである人に，かざしたカードを登録する．"""
        owner = self.members.find(student_id)
        if owner is not None:
            self._admin_changed(f"{owner.name} さんで登録済みのカードです", self._register_for)
            return
        name = self._without_card().get(self._register_for)
        if name is None:  # 選んだ後に，Notion から消えた
            self._admin_changed("選んだ人がメンバー表にいません")
            return
        self.members.register(student_id, self._register_for, datetime.now())
        logger.info("管理者がカードを登録しました: %s → %s", student_id, name)
        self._admin_changed(f"{name} さんのカードを登録しました")

    def _admin_changed(self, text: str, register_for: str = "") -> None:
        """結果を表示する．カードの登録を続けるときだけ register_for を渡す．"""
        logger.info("管理: %s", text)
        self._register_for = register_for
        self.lanesChanged.emit()
        self.adminInfoChanged.emit()
        self._go(State.ADMIN, text, self.ADMIN_TIMEOUT_MS)  # 操作したら放置タイマーを延ばす

    # ---- 払い出し ----

    def _start_dispense(self, lane: int) -> None:
        self._go(State.DISPENSING, "出てくるまで待っててね")
        # dispense() は終わるまで戻らないので，別スレッドで呼ぶ（画面を固めない）
        threading.Thread(target=self._dispense_worker, args=(lane,), name="dispense", daemon=True).start()

    def _dispense_worker(self, lane: int) -> None:
        try:
            self.dispenser.dispense(lane)
            error = ""
        except DispenseError as e:
            error = str(e) or "払い出しに失敗しました"
        except Exception as e:  # 想定外でも画面を止めない
            logger.exception("払い出し中に想定外のエラー")
            error = f"想定外のエラー: {e}"
        self.dispenseFinished.emit(lane, error)

    @Slot(int, str)
    def _on_dispense_finished(self, lane: int, error: str) -> None:
        student_id = self._student_id
        self._student_id = None
        if error or student_id is None:
            # 失敗したら記録しない → その人はもう一度かざせる
            logger.error("払い出しに失敗しました (レーン %d): %s", lane, error)
            self.sound.play("dispense_error")
            self._go(State.ERROR, "うまく出せなかったのだ…\nもう一度かざしてね", self.ERROR_MS)
            return

        # 成功してから記録する
        self.usage.record(student_id, lane, datetime.now())
        if self.notion is not None:
            self.notion.request()  # 定期同期を待たずに，すぐ Notion に送る
        try:
            self.inventory.decrement(lane)
        except OutOfStockError:
            logger.warning("在庫数 0 のレーン %d から出ました．在庫数を確認してください", lane)
        self.lanesChanged.emit()
        self.sound.play("dispensed")
        self._go(State.DONE, "どうぞなのだ！", self.MESSAGE_MS)

    # ---- 内部 ----

    def _is_admin(self, student_id: str) -> bool:
        """config.toml の admin_ids か，メンバー表の「管理者」で決める．"""
        member = self.members.find(student_id)
        return student_id in self.config.app.admin_ids or (member is not None and member.is_admin)

    def _without_card(self) -> dict[str, str]:
        """カードが未登録の人（行の ID → 氏名）．

        本人が名前を選ぶ画面には管理者を出さない（誰でも管理者の名前を選べてしまうため）．
        管理者のカードは，管理画面の「カード」で登録する．
        """
        return dict(self.members.without_card(admins=self._state is State.ADMIN))

    def _lane_ids(self) -> list[int]:
        return [lane.id for lane in self.config.lanes]

    def _go(self, state: State, message: str, timeout_ms: int | None = None) -> None:
        """状態を変える．timeout_ms を指定すると，その時間後に IDLE へ戻る．"""
        self._timer.stop()
        self._state = state
        self._message = message
        self.stateChanged.emit()
        self.messageChanged.emit()
        if timeout_ms is not None:
            self._timer.start(timeout_ms)
        logger.info("状態: %s %s", state.value, message.replace("\n", " "))

    def _on_timeout(self) -> None:
        if self._state is State.CHECKING:  # 同期が終わらなかった．手元のメンバーで続ける
            self._finish_check()
        else:
            self._back_to_idle()

    def _back_to_idle(self) -> None:
        self._student_id = None
        self._go(State.IDLE, "")
