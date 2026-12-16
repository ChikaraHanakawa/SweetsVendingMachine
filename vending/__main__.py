"""エントリポイント."""
from __future__ import annotations

import logging
import logging.handlers
import os
import signal
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

from vending.chime import ChimeScheduler
from vending.config import LOG_PATH, Config, load_config
from vending.controller import Controller
from vending.dispenser import Dispenser, MockDispenser, SerialDispenser
from vending.inventory import Inventory
from vending.members import CsvMemberRepository
from vending.nfc_reader import NfcWorker
from vending.sound import Sound
from vending.usage import CsvUsageStore

logger = logging.getLogger(__name__)

QML_MAIN = Path(__file__).resolve().parent / "qml" / "Main.qml"


def setup_logging() -> None:
    """ログを端末と database/vending.log"""
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.handlers.RotatingFileHandler(
                LOG_PATH, maxBytes=1_000_000, backupCount=5, encoding="utf-8"
            ),
        ],
    )


def make_dispenser(config: Config) -> Dispenser:
    """[serial] enabled = true なら Arduino，そうでなければダミーで払い出す．"""
    if config.serial.enabled:
        logger.info("払い出し: Arduino (%s)", config.serial.port)
        return SerialDispenser(config.serial.port, config.serial.baud, config.serial.timeout_sec)
    logger.info("払い出し: ダミー（MockDispenser）")
    # VENDING_MOCK_FAIL=1 で起動すると，払い出しが必ず失敗する（失敗時の画面の確認用）
    return MockDispenser(fail=os.environ.get("VENDING_MOCK_FAIL") == "1")


def main() -> None:
    setup_logging()
    logging.getLogger("nfc").setLevel(logging.CRITICAL)  # nfcpy 自身のログは抑え，こちらで出す

    config = load_config()
    logger.info(
        "設定を読み込みました (fullscreen=%s, dev_mode=%s, lanes=%d)",
        config.app.fullscreen, config.app.dev_mode, len(config.lanes),
    )

    app = QGuiApplication(sys.argv)
    sound = Sound(config.paths.wav_dir)

    controller = Controller(
        config,
        members=CsvMemberRepository(config.paths.member_csv),
        usage=CsvUsageStore(config.paths.usage_csv, config.app.day_boundary_hour),
        inventory=Inventory(config.paths.inventory_json, config.lanes),
        dispenser=make_dispenser(config),
        sound=sound,
    )

    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("controller", controller)
    engine.load(str(QML_MAIN))

    roots = engine.rootObjects()
    if not roots:
        logger.error("QML の読み込みに失敗しました: %s", QML_MAIN)
        sys.exit(1)

    window = roots[0]
    if config.app.fullscreen:
        window.showFullScreen()

    # ---- 退室チャイム ----
    chime = ChimeScheduler(config.chime, sound)
    chime.start()

    # ---- NFC 読み取りスレッド ----
    nfc_worker = NfcWorker(config.nfc)
    nfc_worker.cardRead.connect(controller.onCardRead)
    nfc_worker.readError.connect(controller.onReadError)
    nfc_worker.connectedChanged.connect(controller.onNfcConnected)
    nfc_thread = threading.Thread(target=nfc_worker.run, name="nfc", daemon=True)
    nfc_thread.start()

    def shutdown() -> None:
        logger.info("終了処理を行います")
        nfc_worker.stop()
        nfc_thread.join(timeout=5)

    app.aboutToQuit.connect(shutdown)

    # ---- Ctrl+C で終了処理を通してから終わる ----
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    signal.signal(signal.SIGTERM, lambda *_: app.quit())
    # Qt のイベントループ中も Python のシグナルハンドラが動くよう，定期的に Python に制御を戻す
    tick = QTimer()
    tick.timeout.connect(lambda: None)
    tick.start(200)

    logger.info("起動しました．Ctrl+C で終了します．")
    ret = app.exec()
    del engine  # 画面を先に破棄する（controller が先に消えると QML がエラーを出す）
    sys.exit(ret)


if __name__ == "__main__":
    main()
