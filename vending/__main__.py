"""エントリポイント."""
from __future__ import annotations

import logging
import signal
import sys
from pathlib import Path

from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

from vending.config import load_config

logger = logging.getLogger(__name__)

QML_MAIN = Path(__file__).resolve().parent / "qml" / "Main.qml"

def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    config = load_config()
    logger.info(
        "設定を読み込みました (fullscreen=%s, dev_mode=%s, lanes=%d)",
        config.app.fullscreen, config.app.dev_mode, len(config.lanes),
    )

    # Qt のイベントループ中は python のシングルハンドラが動かないため，
    # Ctrl+C で即終了できるよう OS 既定の動作に戻しておく.
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    app = QGuiApplication(sys.argv)
    engine = QQmlApplicationEngine()
    engine.load(str(QML_MAIN))

    roots = engine.rootObjects()
    if not roots:
        logger.error("QML の読み込みに失敗しました: %s", QML_MAIN)
        sys.exit(1)

    window = roots[0]
    if config.app.fullscreen:
        window.showFullScreen()

    logger.info("起動しました Ctrl*Cで終了します")
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
